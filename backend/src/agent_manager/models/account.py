"""
账号数据模型。
"""
from datetime import datetime
from sqlalchemy import Column, String, Boolean, DateTime
from ..db.session import Base

class Account(Base):
    __tablename__ = "accounts"

    id = Column(String, primary_key=True, index=True)
    platform = Column(String, nullable=False, index=True)
    # 永远非空：未填写时由服务端按「平台-序号」生成占位名
    name = Column(String, nullable=False)
    # 空串表示尚未确认（登录后由用户补填），不用 NULL 以免与「未设置」混淆
    account_identifier = Column(String, nullable=False)
    # 打码手机号，如 153****8976；只作可辨识补充，不存完整号码
    phone_hint = Column(String, nullable=True)
    credential_id = Column(String, nullable=True)
    status = Column(String, nullable=False, default="ACTIVE")
    enabled = Column(Boolean, default=True)
    notes = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
