"""
登录会话的入参与出参。

出参只暴露会话状态，不含任何 Cookie 值；凭据落库后前端也拿不到。
"""
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel

from ..adapters.base import LoginMode


class LoginStatus(str, Enum):
    """会话状态。verifying 预留给「已拿到凭据、正在验证可用性」的阶段。"""

    PENDING = "pending"
    AWAITING_USER = "awaiting_user"
    VERIFYING = "verifying"
    SUCCESS = "success"
    FAILED = "failed"
    EXPIRED = "expired"


class LoginFailure(str, Enum):
    """失败原因分类；与「额度耗尽」「限流」区分，避免上层误判。"""

    EXPIRED = "expired"
    RISK_BLOCKED = "risk_blocked"
    CREDENTIAL_INVALID = "credential_invalid"
    NETWORK = "network"


class LoginStart(BaseModel):
    platform: str
    account_id: str
    mode: LoginMode = LoginMode.EXTERNAL


class IdentityHints(BaseModel):
    """登录窗口从页面里读到的身份候选，全部可选。

    只做结构约束，取值是否可用由 `services/identity.py` 判定：
    结构非法直接 422，避免脏数据进入服务层。
    """

    email: Optional[str] = None
    username: Optional[str] = None
    uid: Optional[str] = None


class LoginCookieSubmit(BaseModel):
    """登录窗口回传的 Cookie，支持 `a=1; b=2` 与 JSON 两种写法。

    这不是人工入口：只有主进程从分区窗口读到会话 Cookie 后才会调用。
    """

    session_id: str
    cookie: str
    # 身份候选，缺省表示探测没命中；不影响凭据落库
    identity: Optional[IdentityHints] = None
    # 页面存储里探测到的访问令牌。TRAE 的数据面鉴权走 Cloud-IDE-JWT，
    # 会话 Cookie 里没有该值，只能从 localStorage 取；缺省表示未探测到。
    access_token: Optional[str] = None
    # 令牌过期时间（ISO）。平台只在 JWT 的 exp 里给出，解析不到时缺省
    access_token_expires_at: Optional[datetime] = None
    # 会话 Cookie 的最早到期时间（ISO）。取自主进程的 Cookie 元数据：
    # Cookie 往往比令牌活得久，凭据的真实可用期以它为准
    cookie_expires_at: Optional[datetime] = None
    # 未命中身份时回传的响应结构与页面接口，只用于日志诊断，不入库
    diagnostics: Optional[list[str]] = None


class LoginFail(BaseModel):
    """外壳回报失败：登录窗口关闭、超时、或被平台拦截。"""

    session_id: str
    reason: LoginFailure = LoginFailure.NETWORK
    message: str = ""


class LoginRead(BaseModel):
    id: str
    platform: str
    account_id: Optional[str] = None
    # 按字符串读回：历史会话可能有 manual / cookie，不能让旧数据触发校验失败
    mode: str
    status: LoginStatus
    failure_reason: Optional[LoginFailure] = None
    message: Optional[str] = None
    expires_at: Optional[datetime] = None
    # 仅 oauth 会话的首次响应携带：外壳据此打开登录页，不落库
    auth_url: Optional[str] = None

    class Config:
        from_attributes = True
