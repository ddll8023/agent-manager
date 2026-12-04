"""
账号管理业务服务，处理账号数据的业务逻辑与数据库操作。

凭据不经过账号接口：`create_account` / `update_account` 只维护账号字段，
凭据由登录会话调用本模块的 `save_credential()` 写入，保证「凭据从哪来」
只有一条路径。账号删除时同步删除对应凭据，不保留孤儿密文。凭据内容是
结构化 payload（见 services/credentials.py），读取侧只暴露摘要，不回传明文。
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
    def credential_payload(db: Session, account: Account) -> CredentialPayload | None:
        """取出凭据明文，仅供服务层调用平台接口时使用。

        接口层不得调用：读取侧只允许 `to_read()` 的摘要。密文损坏或密钥不匹配
        时返回 None，由调用方按「凭据不可用，请重新登录」处理。
        """
        if not account.credential_id:
            return None
        credential = db.get(Credential, account.credential_id)
        if not credential:
            return None
        try:
            return credential_store.decode(credential.encrypted_data)
        except (InvalidToken, ValueError):
            return None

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
    def _default_name(db: Session, platform: str) -> str:
        """按 `平台-序号` 生成占位名称，跳号直到不重复。

        上限 999：到这一步说明命名规则本身需要重新设计，不应无限尝试。
        """
        for index in range(1, 1000):
            candidate = f"{platform}-{index:02d}"
            if not db.query(Account.id).filter(Account.name == candidate).first():
                return candidate
        raise HTTPException(status_code=400, detail="Too many unnamed accounts on this platform")

    @staticmethod
    def create_account(db: Session, account_in: AccountCreate) -> Account:
        get_platform(account_in.platform)

        # 名称可留空：主路径是「选平台 → 登录」，名称之后可改
        name = (account_in.name or "").strip() or AccountService._default_name(db, account_in.platform)

        db_account = Account(
            id=str(uuid.uuid4()),
            platform=account_in.platform,
            name=name,
            # 标识只由登录身份识别写入，这里始终从空开始
            account_identifier="",
            notes=account_in.notes,
        )
        db.add(db_account)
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
        update_data = account_in.model_dump(exclude_unset=True)

        # 名称非空由服务端兜底：界面允许留空提交，但库里不允许出现无名账号
        if "name" in update_data:
            name = (update_data["name"] or "").strip()
            if not name:
                raise HTTPException(status_code=400, detail="Account name cannot be empty")
            update_data["name"] = name

        for key, value in update_data.items():
            setattr(account, key, value)

        # 只记录字段名，不记录字段值：notes 与 account_identifier 都可能含敏感信息
        changed = sorted(update_data)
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
