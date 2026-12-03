"""
凭据结构与摘要。

凭据明文只出现在写入路径：手工凭据来自接口入参，登录凭据来自登录会话。
读取侧只暴露 `CredentialSummary`，不含 secret 与任何 cookie 值。

存储形态为整个模型的 JSON 密文，因此新增字段不需要改表结构；旧数据
（升级前直接存的字符串）由 `services/credentials.py` 回退为 manual。
"""
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class CredentialKind(str, Enum):
    """凭据来源。manual 为手工粘贴，cookie 为浏览器会话导出（登录窗口或手工复制）。"""
    MANUAL = "manual"
    COOKIE = "cookie"


class CredentialPayload(BaseModel):
    """凭据全文，仅在内存中短暂存在，落库前整体加密。"""

    kind: CredentialKind = CredentialKind.MANUAL
    # 手工凭据的原文（如 API key、口令）；cookie 类凭据不填，改用 cookies
    secret: Optional[str] = None
    cookies: dict[str, str] = Field(default_factory=dict)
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
