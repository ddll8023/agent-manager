"""
签到 API 路由。

`overview` / `status` 实时查平台，`claim` 会真实领取当日额度，`records` 只读本地
历史。三个查询接口分开是为了让界面能只刷新状态而不触发签到。
"""
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db.session import get_db
from ..schemas.checkins import (
    CheckinRecordPage,
    CheckinRecordQuery,
    CheckinResultRead,
    CheckinStatusRead,
)
from ..services.checkins import CheckinService
from .response import ApiResponse, success

router = APIRouter()


@router.post("/overview", response_model=ApiResponse[list[CheckinStatusRead]])
def checkin_overview(db: Session = Depends(get_db)):
    """全部账号的今日签到状态，单账号失败写在各自的 error 字段。"""
    return success(CheckinService.overview(db))


@router.post("/status", response_model=ApiResponse[CheckinStatusRead])
def checkin_status(account_id: str, db: Session = Depends(get_db)):
    """单账号签到状态。"""
    return success(CheckinService.status(db, account_id))


@router.post("/claim", response_model=ApiResponse[CheckinResultRead])
def claim_checkin(account_id: str, db: Session = Depends(get_db)):
    """执行签到。已签到、不满足条件都按正常结果返回，不算 HTTP 错误。"""
    return success(CheckinService.claim(db, account_id))


@router.post("/records", response_model=ApiResponse[CheckinRecordPage])
def checkin_records(query: CheckinRecordQuery, db: Session = Depends(get_db)):
    """签到历史，最新在前。"""
    return success(CheckinService.records(db, query.account_id, query.page, query.page_size))
