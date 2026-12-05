"""
额度 API 路由。

`refresh` 会真的调用平台接口并写快照；`list` 与 `history` 只读本地快照，
不触发平台请求，因此列表与报表打开时不会因为平台超时而卡住。`history` 返回
单账号按 `fetched_at` 升序的批次，供报表趋势使用。
"""
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db.session import get_db
from ..schemas.quotas import (
    AccountQuotaRead,
    QuotaHistoryBatch,
    QuotaHistoryQuery,
    QuotaSnapshotRead,
)
from ..services.quotas import QuotaService
from .response import ApiResponse, success

router = APIRouter()


@router.post("/refresh", response_model=ApiResponse[list[QuotaSnapshotRead]])
def refresh_quota(account_id: str, db: Session = Depends(get_db)):
    """刷新单账号额度，返回本次写入的分组快照。"""
    rows = QuotaService.refresh(db, account_id)
    return success([QuotaSnapshotRead.model_validate(row) for row in rows])


@router.post("/list", response_model=ApiResponse[list[AccountQuotaRead]])
def list_quotas(account_id: Optional[str] = None, db: Session = Depends(get_db)):
    """按账号返回最新一批快照；不传 account_id 表示全部账号。"""
    return success([AccountQuotaRead(**item) for item in QuotaService.latest(db, account_id)])


@router.post("/history", response_model=ApiResponse[list[QuotaHistoryBatch]])
def quota_history(
    account_id: str,
    payload: QuotaHistoryQuery,
    db: Session = Depends(get_db),
):
    """单账号额度历史批次，供报表趋势使用。"""
    return success(
        [
            QuotaHistoryBatch(**item)
            for item in QuotaService.history(db, account_id, payload.days)
        ]
    )
