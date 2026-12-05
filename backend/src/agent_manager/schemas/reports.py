"""
额度与用量报表的入参与出参。

报表只聚合本地账号与额度快照，不触发平台请求。平台概览展示最新状态；
账号明细与本期消耗按所选周期内的快照计算。签到只保留一个次要摘要。
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class QuotaReportQuery(BaseModel):
    """统计周期。`None` 表示全部时间，其余按最近 N 天。"""

    days: Optional[int] = Field(default=7, ge=1, le=365)


class PlatformOverview(BaseModel):
    """单个平台的账号与最新额度概览。"""

    platform: str
    accounts: int
    # 有快照的账号数；剩余合计只汇总这些账号里可求和的部分
    refreshed_accounts: int
    remaining_total: Optional[float] = None
    # 账号快照单位一致时给出，混合单位为空
    unit: Optional[str] = None
    refreshed_at: Optional[datetime] = None


class QuotaGroupReport(BaseModel):
    """账号下的一个额度分组。"""

    quota_type: Optional[str] = None
    total: Optional[float] = None
    remaining: Optional[float] = None
    used: Optional[float] = None
    unit: Optional[str] = None
    # 周期内按快照差值估算；快照不足两次或 used 缺失时为空
    period_used: Optional[float] = None


class AccountQuotaReport(BaseModel):
    """单个账号的额度明细。未刷新过的账号 groups 为空。"""

    account_id: str
    account_name: str
    platform: str
    enabled: bool
    status: str
    refreshed_at: Optional[datetime] = None
    remaining_total: Optional[float] = None
    used_total: Optional[float] = None
    period_used: Optional[float] = None
    groups: list[QuotaGroupReport] = Field(default_factory=list)


class CheckinSummary(BaseModel):
    total: int = 0
    success: int = 0
    already: int = 0
    failed: int = 0
    reward_total: Optional[float] = None


class QuotaReportSummary(BaseModel):
    generated_at: datetime
    days: Optional[int] = None
    platforms: list[PlatformOverview] = Field(default_factory=list)
    accounts: list[AccountQuotaReport] = Field(default_factory=list)
    checkins: CheckinSummary = Field(default_factory=CheckinSummary)
