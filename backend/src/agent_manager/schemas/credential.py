"""
凭据结构与摘要。

凭据明文只出现在写入路径：由登录会话写入，账号接口不接收凭据。

写入形态有三种：`oauth`（WorkBuddy 插件授权换到的令牌）、`token`（TRAE 窗口里取到的
访问令牌，同时保留会话 Cookie——TRAE 的接口用 Cookie 即可鉴权，令牌只是兜底）、
`cookie`（窗口登录未取到令牌，Qoder CN 只走这条；Qoder CN 的 uid 在登录提交时
由网页额度接口回填到 `platform_uid`）。`manual` 只用于读回历史数据。

读取侧只暴露 `CredentialSummary`，不含 secret、cookie 值与令牌。

存储形态为整个模型的 JSON 密文，因此新增字段不需要改表结构；旧数据
（升级前直接存的字符串）由 `services/credentials.py` 回退为 manual。
"""
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class CredentialKind(str, Enum):
    """凭据来源。

    manual 为历史形态；oauth（WorkBuddy）、token（TRAE）、cookie（未取到令牌或 Qoder CN）为当前写入形态。
    """
    MANUAL = "manual"
    COOKIE = "cookie"
    OAUTH = "oauth"
    # 登录窗口从页面存储取到的访问令牌（TRAE 的 Cloud-IDE-JWT 走这条）
    TOKEN = "token"


class OAuthTokens(BaseModel):
    """OAuth 授权换来的令牌。access 会过期，refresh 用于续期。"""

    access_token: str
    refresh_token: Optional[str] = None
    token_type: Optional[str] = None
    # 平台侧域，调用 /v2 接口时需要放在 X-Domain
    domain: Optional[str] = None
    expires_in: Optional[int] = None


class CredentialPayload(BaseModel):
    """凭据全文，仅在内存中短暂存在，落库前整体加密。"""

    kind: CredentialKind = CredentialKind.MANUAL
    # 手工凭据的原文（如 API key、口令）；cookie 类凭据不填，改用 cookies
    secret: Optional[str] = None
    cookies: dict[str, str] = Field(default_factory=dict)
    # oauth 类凭据的令牌；cookies 与 oauth 互斥，按 kind 区分
    oauth: Optional[OAuthTokens] = None
    local_storage: Optional[dict[str, str]] = None
    # 平台侧账号标识与浏览器指纹：部分平台的风控与接口校验依赖它们
    platform_uid: Optional[str] = None
    user_agent: Optional[str] = None
    captured_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None


class CredentialSummary(BaseModel):
    """读取侧可见的凭据元信息，用于界面判断来源与是否过期。"""

    kind: CredentialKind
    captured_at: datetime
    expires_at: Optional[datetime] = None
    has_secret: bool
