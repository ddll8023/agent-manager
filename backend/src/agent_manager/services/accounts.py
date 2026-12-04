"""
账号管理业务服务，处理账号数据的业务逻辑与数据库操作。

凭据在此处完成加密与级联维护：账号创建/更新时写入 credentials 表，
账号删除时同步删除对应凭据，不保留孤儿密文。凭据内容是结构化 payload
（见 services/credentials.py），读取侧只暴露摘要，不回传明文。
"""
import uuid

from cryptography.fernet import InvalidToken
from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..adapters.base import get_platform
from ..models.account import Account
from ..models.credential import Credential
from ..schemas.accounts import AccountCreate, AccountRead, AccountUpdate
from ..schemas.credential import CredentialPayload, CredentialSummary
from . import credentials as credential_store
from .operation_logs import OperationLogService


class AccountService:
    @staticmethod
    def save_credential(db: Session, account: Account, payload: CredentialPayload) -> None:
        """写入或覆盖账号凭据密文；已有凭据就地更新，不产生多余记录。"""
        encrypted = credential_store.encode(payload)
        if account.credential_id:
            credential = db.get(Credential, account.credential_id)
            if credential:
                credential.encrypted_data = encrypted
                return
        credential = Credential(id=str(uuid.uuid4()), encrypted_data=encrypted)
        db.add(credential)
        db.flush()
        account.credential_id = credential.id

    @staticmethod
    def _summary(encrypted: str | None) -> CredentialSummary | None:
        """摘要失败不阻断列表：密文损坏或密钥变更时返回 None，界面按未录入展示。"""
        if not encrypted:
            return None
        try:
            return credential_store.summarize(encrypted)
        except (InvalidToken, ValueError):
            return None

    @staticmethod
    def to_read(db: Session, account: Account) -> AccountRead:
        """把 ORM 账号转成出参，并补上凭据摘要。"""
        data = AccountRead.model_validate(account)
        encrypted = None
        if account.credential_id:
            credential = db.get(Credential, account.credential_id)
            encrypted = credential.encrypted_data if credential else None
        data.credential_summary = AccountService._summary(encrypted)
        return data

    @staticmethod
    def to_read_list(db: Session, accounts: list[Account]) -> list[AccountRead]:
        """批量转换：一次取出全部凭据，避免逐条查询。"""
        credential_ids = [account.credential_id for account in accounts if account.credential_id]
        encrypted_by_id: dict[str, str] = {}
        if credential_ids:
            rows = db.query(Credential).filter(Credential.id.in_(credential_ids)).all()
            encrypted_by_id = {row.id: row.encrypted_data for row in rows}

        results = []
        for account in accounts:
            data = AccountRead.model_validate(account)
            data.credential_summary = AccountService._summary(encrypted_by_id.get(account.credential_id or ""))
            results.append(data)
        return results

    @staticmethod
    def create_account(db: Session, account_in: AccountCreate) -> Account:
        get_platform(account_in.platform)
        db_account = Account(
            id=str(uuid.uuid4()),
            **account_in.model_dump(exclude={"credential"}),
        )
        db.add(db_account)
        if account_in.credential:
            AccountService.save_credential(db, db_account, CredentialPayload(secret=account_in.credential))
        OperationLogService.record(
            db,
            "account.create",
            account_id=db_account.id,
            message=f"新增账号「{db_account.name}」（{db_account.platform}）",
        )
        db.commit()
        db.refresh(db_account)
        return db_account

    @staticmethod
    def list_accounts(db: Session) -> list[Account]:
        return db.query(Account).all()

    @staticmethod
    def get_account(db: Session, account_id: str) -> Account:
        account = db.query(Account).filter(Account.id == account_id).first()
        if not account:
            raise HTTPException(status_code=404, detail="Account not found")
        return account

    @staticmethod
    def update_account(db: Session, account_id: str, account_in: AccountUpdate) -> Account:
        account = AccountService.get_account(db, account_id)
        update_data = account_in.model_dump(exclude_unset=True, exclude={"credential"})
        for key, value in update_data.items():
            setattr(account, key, value)
        if account_in.credential is not None:
            AccountService.save_credential(db, account, CredentialPayload(secret=account_in.credential))

        # 只记录字段名，不记录字段值：notes 与 account_identifier 都可能含敏感信息
        changed = sorted(update_data)
        if account_in.credential is not None:
            changed.append("credential")
        OperationLogService.record(
            db,
            "account.update",
            account_id=account.id,
            message=f"修改账号「{account.name}」，字段：{', '.join(changed) or '无'}",
        )
        db.commit()
        db.refresh(account)
        return account

    @staticmethod
    def delete_account(db: Session, account_id: str) -> None:
        account = AccountService.get_account(db, account_id)
        if account.credential_id:
            credential = db.get(Credential, account.credential_id)
            if credential:
                db.delete(credential)
        # 账号删除后日志里的 account_id 无法再反查名称，把名称写进 message
        OperationLogService.record(
            db,
            "account.delete",
            account_id=account.id,
            message=f"删除账号「{account.name}」（{account.platform}）及其凭据",
        )
        db.delete(account)
        db.commit()
