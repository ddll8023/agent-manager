"""
额度快照数据模型。

一次刷新保存一条记录，不覆盖历史：额度变化只能通过时间序列还原，
就地更新会丢掉「上次剩余多少」这个唯一有效的判断依据。

平台未返回的字段一律留空，不用 0 或推算值填充——0 与「未知」在界面上
语义完全不同，混用会让额度展示失去可信度。
"""
from datetime import datetime

from sqlalchemy import Column, DateTime, Float, String

from ..db.session import Base


class QuotaSnapshot(Base):
    __tablename__ = "quota_snapshots"

    id = Column(String, primary_key=True, index=True)
    account_id = Column(String, nullable=False, index=True)
    # 额度类型由平台定义（如 daily / package / credit），本项目不预设枚举
    quota_type = Column(String, nullable=True)
    total = Column(Float, nullable=True)
    remaining = Column(Float, nullable=True)
    used = Column(Float, nullable=True)
    # 单位同样由平台决定，如次 / 点 / CNY
    unit = Column(String, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    fetched_at = Column(DateTime, default=datetime.utcnow, index=True)
