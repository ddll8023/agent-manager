"""
账号管理 API 路由定义，处理账号的增删改查。
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..adapters.base import list_platforms
from ..db.session import get_db
from ..schemas.accounts import AccountRead, AccountCreate, AccountUpdate, PlatformRead
from ..services.accounts import AccountService
from .response import success, ApiResponse

router = APIRouter()

@router.post("/platforms", response_model=ApiResponse[list[PlatformRead]])
def platform_options():
    """平台清单与能力声明，前端据此渲染平台选项与可用登录方式。"""
    return success([
        PlatformRead(
            key=spec.key,
            display_name=spec.display_name,
            login_modes=list(spec.login_modes),
            capabilities=list(spec.capabilities),
            verified_capabilities=list(spec.verified_capabilities),
            login_url=spec.login_url,
        )
        for spec in list_platforms()
    ])

@router.post("/create", response_model=ApiResponse[AccountRead])
def create_account(account_in: AccountCreate, db: Session = Depends(get_db)):
    account = AccountService.create_account(db, account_in)
    return success(AccountService.to_read(db, account))

@router.post("/list", response_model=ApiResponse[list[AccountRead]])
def list_accounts(db: Session = Depends(get_db)):
    accounts = AccountService.list_accounts(db)
    return success(AccountService.to_read_list(db, accounts))

@router.post("/get", response_model=ApiResponse[AccountRead])
def get_account(account_id: str, db: Session = Depends(get_db)):
    account = AccountService.get_account(db, account_id)
    return success(AccountService.to_read(db, account))

@router.post("/update", response_model=ApiResponse[AccountRead])
def update_account(account_id: str, account_in: AccountUpdate, db: Session = Depends(get_db)):
    account = AccountService.update_account(db, account_id, account_in)
    return success(AccountService.to_read(db, account))

@router.post("/delete", response_model=ApiResponse[None])
def delete_account(account_id: str, db: Session = Depends(get_db)):
    AccountService.delete_account(db, account_id)
    return success(None, "Account deleted")
