"""
登录会话 API：发起、提交 Cookie、轮询、取消。

所有接口用 POST，会话标识走查询参数，与账号接口的约定保持一致。
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db.session import get_db
from ..schemas.logins import LoginCookieSubmit, LoginFail, LoginRead, LoginStart
from ..services.logins import LoginService
from .response import ApiResponse, success

router = APIRouter()


@router.post("/start", response_model=ApiResponse[LoginRead])
def start_login(payload: LoginStart, db: Session = Depends(get_db)):
    return success(LoginService.start(db, payload))


@router.post("/submit", response_model=ApiResponse[LoginRead])
def submit_cookie(payload: LoginCookieSubmit, db: Session = Depends(get_db)):
    return success(LoginService.submit_cookie(db, payload))


@router.post("/fail", response_model=ApiResponse[LoginRead])
def fail_login(payload: LoginFail, db: Session = Depends(get_db)):
    return success(LoginService.fail(db, payload.session_id, payload.reason, payload.message))


@router.post("/poll", response_model=ApiResponse[LoginRead])
def poll_login(session_id: str, db: Session = Depends(get_db)):
    return success(LoginService.get(db, session_id))


@router.post("/cancel", response_model=ApiResponse[LoginRead])
def cancel_login(session_id: str, db: Session = Depends(get_db)):
    return success(LoginService.cancel(db, session_id))
