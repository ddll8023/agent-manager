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
    # 空串表示尚未确认：登录成功后由用户补填，库内不用 NULL 以免与「未设置」混淆
    account_identifier: str
    # 打码手机号，仅 oauth 授权能提供
    phone_hint: Optional[str] = None
    notes: Optional[str] = None


class AccountCreate(BaseModel):
    """新建账号只需要平台。

    `name` 留空时按 `平台-序号` 自动生成；`account_identifier` 不接受入参，
    它只由登录时的身份识别写入。这样「选择平台 → 登录」是唯一主路径。
    """

    platform: str
    name: Optional[str] = None
    notes: Optional[str] = None


class AccountUpdate(BaseModel):
    """只允许改名称、状态、启用与备注。

    `account_identifier` 不在其中：它是登录时自动识别的结果，不提供人工写入路径，
    否则「标识从哪来」会有两个答案。
    """

    name: Optional[str] = None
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
