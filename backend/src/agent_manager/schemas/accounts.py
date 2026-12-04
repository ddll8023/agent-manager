"""
账号管理 Pydantic Schema。

凭据不经过账号接口：账号表单只接收平台、名称、标识与备注，凭据一律由
登录会话（`/logins/submit`）采集后写入，读取侧只暴露 `credential_id` 与
不含内容的摘要。这样「哪个通道能改凭据」只有一处答案。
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
    """新建账号只建账号本身；凭据随后由登录采集，不在此入参。"""


class AccountUpdate(BaseModel):
    name: Optional[str] = None
    account_identifier: Optional[str] = None
    status: Optional[str] = None
    enabled: Optional[bool] = None
    notes: Optional[str] = None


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
