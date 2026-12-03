"""
凭据数据模型，用于加密存储账号凭据。
"""
from datetime import datetime
from sqlalchemy import Column, String, DateTime
from ..db.session import Base

class Credential(Base):
    __tablename__ = "credentials"

    id = Column(String, primary_key=True, index=True)
    encrypted_data = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
