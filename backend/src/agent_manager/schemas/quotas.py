"""
额度相关 Pydantic Schema。

出参按账号聚合：一次刷新写入同一 `fetched_at` 的多行分组快照，界面需要的是
「这个账号当前各分组还剩多少」，而不是散落的明细行。`AccountQuotaRead` 是最新
批次；`QuotaHistoryBatch` 是按 `fetched_at` 升序的历史批次，供报表趋势使用。

`remaining_total` 只在全部分组单位一致时给出，跨单位（如 credits 与次）不做
求和——与产品约定「不跨平台求和」同理，混合单位相加得到的是无意义数字。
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class QuotaSnapshotRead(BaseModel):
    """单条分组快照。平台未返回的数值为 None，界面显示「—」而不是 0。"""

    id: str
    account_id: str
    # 平台定义的分组标识，如 plan_base / plan_bonus / addon / benefit
    quota_type: Optional[str] = None
    total: Optional[float] = None
    remaining: Optional[float] = None
    used: Optional[float] = None
    unit: Optional[str] = None
    fetched_at: datetime

    class Config:
        from_attributes = True


class AccountQuotaRead(BaseModel):
    """单账号的最新一批快照。`fetched_at` 为空表示从未刷新过。"""

    account_id: str
    fetched_at: Optional[datetime] = None
    remaining_total: Optional[float] = None
    snapshots: list[QuotaSnapshotRead] = Field(default_factory=list)


class QuotaHistoryQuery(BaseModel):
    """额度历史周期。`None` 表示全部时间。"""

    days: Optional[int] = Field(default=7, ge=1, le=365)


class QuotaHistoryBatch(BaseModel):
    """一次刷新对应的整批快照，按 `fetched_at` 升序。"""

    fetched_at: datetime
    remaining_total: Optional[float] = None
    snapshots: list[QuotaSnapshotRead] = Field(default_factory=list)
