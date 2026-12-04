"""
签到记录数据模型。

每次签到尝试一条记录，成功与失败都保留：失败原因（已签到、凭据失效、
平台风控）是判断「今天到底签没签」的必要信息，只记成功会让状态失真。

`source` 区分 manual 与 auto，用于统计自动签到是否真正生效。
"""
from datetime import datetime

from sqlalchemy import Column, DateTime, Float, String

from ..db.session import Base


class CheckinRecord(Base):
    __tablename__ = "checkin_records"

    id = Column(String, primary_key=True, index=True)
    account_id = Column(String, nullable=False, index=True)
    # success / already_checked / failed / unsupported
    status = Column(String, nullable=False, default="failed")
    # 平台可能返回奖励数值与单位；不返回时留空，不写 0
    reward_value = Column(Float, nullable=True)
    reward_unit = Column(String, nullable=True)
    # manual / auto
    source = Column(String, nullable=False, default="manual")
    message = Column(String, nullable=True)
    attempted_at = Column(DateTime, default=datetime.utcnow, index=True)
