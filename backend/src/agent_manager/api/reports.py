"""
额度与用量报表 API。

只读取本地账号与额度快照，不触发平台请求；周期由请求体的 `days` 控制，
`null` 表示全部时间。
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db.session import get_db
from ..schemas.reports import QuotaReportQuery, QuotaReportSummary
from ..services.reports import ReportService
from .response import ApiResponse, success

router = APIRouter()


@router.post("/quota", response_model=ApiResponse[QuotaReportSummary])
def quota_report(payload: QuotaReportQuery, db: Session = Depends(get_db)):
    """平台概览、账号额度明细、周期消耗与签到摘要。"""
    return success(ReportService.quota_report(db, payload.days))
