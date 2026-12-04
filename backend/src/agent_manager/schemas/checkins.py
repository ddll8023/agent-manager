"""
签到相关 Pydantic Schema。

状态出参与历史记录分开：

- 状态是平台实时结果，不落库，带 `error` 字段——批量查询里单个账号失败不应
  让整页挂掉，界面按「状态未知」展示该账号；
- 历史来自 `checkin_records`，成功与失败都保留，用于判断「今天到底签没签」。

奖励单位按平台原文留空：签到接口只返回数值，不声明单位，补一个单位就是猜测。
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class CheckinStatusRead(BaseModel):
    """单账号的签到活动状态。"""

    account_id: str
    # 领取接口是否已在本机实测通过。为假时界面仍允许点击，但必须标注「未实测」：
    # 状态查询已验证只说明认证与路径正确，不等于领取动作验证过
    claim_verified: bool = False
    active: bool = False
    checked_in: bool = False
    streak_days: Optional[int] = None
    daily_credit: Optional[float] = None
    today_credit: Optional[float] = None
    total_credits: Optional[float] = None
    activity_name: Optional[str] = None
    claim_button_text: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    week_progress: list[bool] = []
    # 查询失败原因；有值时其余字段按未知处理，界面不显示「未签到」以免误判
    error: Optional[str] = None


class CheckinRecordRead(BaseModel):
    """一条签到尝试记录。`status` 取值 success / already_checked / failed / unsupported。"""

    id: str
    account_id: str
    status: str
    reward_value: Optional[float] = None
    reward_unit: Optional[str] = None
    # manual / auto
    source: str
    message: Optional[str] = None
    attempted_at: datetime

    class Config:
        from_attributes = True


class CheckinResultRead(BaseModel):
    """一次签到尝试的结果。`outcome` 为平台语义，与落库的 status 不同。"""

    account_id: str
    outcome: str
    credit: Optional[float] = None
    streak_days: Optional[int] = None
    message: str
    record: Optional[CheckinRecordRead] = None


class CheckinRecordQuery(BaseModel):
    """历史记录筛选。空 account_id 表示全部账号。"""

    account_id: Optional[str] = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class CheckinRecordPage(BaseModel):
    items: list[CheckinRecordRead]
    total: int
    page: int
    page_size: int
