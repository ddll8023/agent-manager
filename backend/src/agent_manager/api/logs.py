"""
操作日志 API：分页列表、操作类型选项、单条详情。

筛选条件放在请求体（字段多，走查询串会过长），资源标识仍走查询参数，
与账号、登录接口的约定保持一致。
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db.session import get_db
from ..schemas.logs import LogExportRead, LogOperationRead, LogPage, LogQuery, LogRead
from ..services.operation_logs import OPERATIONS, OperationLogService
from .response import ApiResponse, success

router = APIRouter()


@router.post("/list", response_model=ApiResponse[LogPage])
def list_logs(payload: LogQuery, db: Session = Depends(get_db)):
    items, total = OperationLogService.query(
        db,
        account_id=payload.account_id,
        operation=payload.operation,
        status=payload.status,
        keyword=payload.keyword,
        start_at=payload.start_at,
        end_at=payload.end_at,
        page=payload.page,
        page_size=payload.page_size,
    )
    return success(
        LogPage(items=items, total=total, page=payload.page, page_size=payload.page_size)
    )


@router.post("/export", response_model=ApiResponse[LogExportRead])
def export_logs(payload: LogQuery, db: Session = Depends(get_db)):
    """按当前筛选条件导出 CSV，返回内容与是否截断。"""
    content, truncated = OperationLogService.export(
        db,
        account_id=payload.account_id,
        operation=payload.operation,
        status=payload.status,
        keyword=payload.keyword,
        start_at=payload.start_at,
        end_at=payload.end_at,
    )
    filename = f"operation-logs-{datetime.now().strftime('%Y%m%d-%H%M%S')}.csv"
    return success(LogExportRead(filename=filename, content=content, truncated=truncated))


@router.post("/operations", response_model=ApiResponse[list[LogOperationRead]])
def list_operations():
    """操作类型清单，供筛选下拉使用；新增记录点后自动出现在这里。"""
    return success([LogOperationRead(key=key, label=label) for key, label in OPERATIONS.items()])


@router.post("/detail", response_model=ApiResponse[LogRead])
def get_log(log_id: str, db: Session = Depends(get_db)):
    item = OperationLogService.get(db, log_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Log not found")
    return success(item)
