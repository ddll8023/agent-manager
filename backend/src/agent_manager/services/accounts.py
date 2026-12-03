"""
账号管理业务服务，处理账号数据的业务逻辑与数据库操作。
"""
from sqlalchemy.orm import Session
import uuid
from ..models.account import Account
from ..schemas.accounts import AccountCreate, AccountUpdate
from fastapi import HTTPException

class AccountService:
    @staticmethod
    def create_account(db: Session, account_in: AccountCreate) -> Account:
        db_account = Account(
            id=str(uuid.uuid4()),
            **account_in.dict()
        )
        db.add(db_account)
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
        update_data = account_in.dict(exclude_unset=True)
        for key, value in update_data.items():
            setattr(account, key, value)
        db.commit()
        db.refresh(account)
        return account

    @staticmethod
    def delete_account(db: Session, account_id: str) -> None:
        account = AccountService.get_account(db, account_id)
        db.delete(account)
        db.commit()
