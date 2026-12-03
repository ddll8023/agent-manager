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
    name = Column(String, nullable=False)
    account_identifier = Column(String, nullable=False)
    credential_id = Column(String, nullable=True)
    status = Column(String, nullable=False, default="ACTIVE")
    enabled = Column(Boolean, default=True)
    notes = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
