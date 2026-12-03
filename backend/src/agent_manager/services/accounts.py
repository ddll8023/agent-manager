"""
账号管理业务服务，处理账号数据的业务逻辑与数据库操作。

凭据在此处完成加密与级联维护：账号创建/更新时写入 credentials 表，
账号删除时同步删除对应凭据，不保留孤儿密文。
"""
import uuid

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..core.security import encrypt_credential
from ..models.account import Account
from ..models.credential import Credential
from ..schemas.accounts import AccountCreate, AccountUpdate


class AccountService:
    @staticmethod
    def _save_credential(db: Session, account: Account, plaintext: str) -> None:
        """写入或覆盖账号凭据密文；已有凭据就地更新，不产生多余记录。"""
        encrypted = encrypt_credential(plaintext)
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
    def create_account(db: Session, account_in: AccountCreate) -> Account:
        db_account = Account(
            id=str(uuid.uuid4()),
            **account_in.model_dump(exclude={"credential"}),
        )
        db.add(db_account)
        if account_in.credential:
            AccountService._save_credential(db, db_account, account_in.credential)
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
            AccountService._save_credential(db, account, account_in.credential)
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
        db.delete(account)
        db.commit()
