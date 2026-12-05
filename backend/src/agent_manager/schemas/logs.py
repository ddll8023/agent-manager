"""
操作日志的 Pydantic Schema。

出参直接由 `OperationLogService` 组装好的字典构造，不做 ORM 校验：
`account_name` 来自连接查询，不属于 OperationLog 模型。
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class LogRead(BaseModel):
    id: str
    account_id: Optional[str] = None
    account_name: Optional[str] = None
    operation: str
    operation_label: str
    # success / failed
    status: str
    message: Optional[str] = None
    created_at: datetime


class LogQuery(BaseModel):
    """列表与导出共用的筛选条件。空值表示不限制，分页参数在服务层夹紧。"""

    account_id: Optional[str] = None
    operation: Optional[str] = None
    status: Optional[str] = None
    keyword: Optional[str] = None
    # 前端按本地日期选择区间后转成带时区的 ISO 串，服务层统一换算为 naive UTC
    start_at: Optional[datetime] = None
    end_at: Optional[datetime] = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class LogExportRead(BaseModel):
    """CSV 导出结果。`truncated` 为真表示超过单次上限、只返回了前一部分。"""

    filename: str
    content: str
    truncated: bool = False


class LogPage(BaseModel):
    items: list[LogRead]
    total: int
    page: int
    page_size: int


class LogOperationRead(BaseModel):
    """操作类型选项，前端筛选下拉直接取用。"""

    key: str
    label: str
