"""
账号管理 API 路由定义，处理账号的增删改查。
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db.session import get_db
from ..schemas.accounts import AccountRead, AccountCreate, AccountUpdate
from ..services.accounts import AccountService
from .response import success, ApiResponse

router = APIRouter()

@router.post("/create", response_model=ApiResponse[AccountRead])
def create_account(account_in: AccountCreate, db: Session = Depends(get_db)):
    account = AccountService.create_account(db, account_in)
    return success(account)

@router.post("/list", response_model=ApiResponse[list[AccountRead]])
def list_accounts(db: Session = Depends(get_db)):
    accounts = AccountService.list_accounts(db)
    return success(accounts)

@router.post("/get", response_model=ApiResponse[AccountRead])
def get_account(account_id: str, db: Session = Depends(get_db)):
    account = AccountService.get_account(db, account_id)
    return success(account)

@router.post("/update", response_model=ApiResponse[AccountRead])
def update_account(account_id: str, account_in: AccountUpdate, db: Session = Depends(get_db)):
    account = AccountService.update_account(db, account_id, account_in)
    return success(account)

@router.post("/delete", response_model=ApiResponse[None])
def delete_account(account_id: str, db: Session = Depends(get_db)):
    AccountService.delete_account(db, account_id)
    return success(None, "Account deleted")
