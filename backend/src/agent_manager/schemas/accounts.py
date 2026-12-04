"""
账号管理 Pydantic Schema。

凭据只以明文形式进入接口，不落库也不回传：写入时由 service 加密进 credentials 表，
读取时只暴露 credential_id 与不含内容的摘要，符合「前端不得获取完整认证凭据」的约束。
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from ..adapters.base import LoginMode, PlatformCapability
from .credential import CredentialSummary


class AccountBase(BaseModel):
    platform: str
    name: str
    account_identifier: str
    notes: Optional[str] = None


class AccountCreate(AccountBase):
    # 明文凭据，仅用于入参；为空表示先建账号、后补凭据
    credential: Optional[str] = None


class AccountUpdate(BaseModel):
    name: Optional[str] = None
    account_identifier: Optional[str] = None
    status: Optional[str] = None
    enabled: Optional[bool] = None
    notes: Optional[str] = None
    # 传入即覆盖凭据密文；不传表示保持不变
    credential: Optional[str] = None


class AccountRead(AccountBase):
    id: str
    credential_id: Optional[str] = None
    # 由 service 注入：凭据来源与时效，不含任何密文内容
    credential_summary: Optional[CredentialSummary] = None
    status: str
    enabled: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class PlatformRead(BaseModel):
    """平台声明出参，供前端按平台渲染可用的登录方式。

    `capabilities` 是平台声明，`verified_capabilities` 是本机实测通过的子集；
    界面用后者决定额度、签到入口是否可点，未验证能力不得渲染成可用功能。
    """

    key: str
    display_name: str
    login_modes: list[LoginMode]
    capabilities: list[PlatformCapability]
    verified_capabilities: list[PlatformCapability] = []
    login_url: Optional[str] = None
