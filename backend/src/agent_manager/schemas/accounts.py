"""
账号管理 Pydantic Schema。
"""
from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class AccountBase(BaseModel):
    platform: str
    name: str
    account_identifier: str
    notes: Optional[str] = None

class AccountCreate(AccountBase):
    # 创建时不需要 ID
    pass

class AccountUpdate(BaseModel):
    name: Optional[str] = None
    account_identifier: Optional[str] = None
    credential_id: Optional[str] = None
    status: Optional[str] = None
    enabled: Optional[bool] = None
    notes: Optional[str] = None

class AccountRead(AccountBase):
    id: str
    credential_id: Optional[str] = None
    status: str
    enabled: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
