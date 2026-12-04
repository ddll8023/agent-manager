"""
登录会话编排。

会话是状态机：`pending → awaiting_user → (verifying) → success / failed / expired`。
凭据只在这里写入一次，且统一经 `AccountService.save_credential()`，不直接操作
credentials 表。

采集通道只有一条：Electron 主进程开独立分区窗口登录平台，拿到会话 Cookie 后
回调 `/logins/submit`。手工录入凭据与用户自行粘贴 Cookie 的入口均已停用，
`submit_cookie` 只服务于登录窗口的回传，不是人工入口。

后端不启动任何浏览器，也不接触平台登录页。
"""
import json
import uuid
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..adapters.base import LoginMode, get_platform
from ..models.login_session import LoginSession
from ..schemas.credential import CredentialKind, CredentialPayload
from ..schemas.logins import LoginCookieSubmit, LoginFailure, LoginStart, LoginStatus
from .accounts import AccountService
from .identity import resolve as resolve_identity
from .operation_logs import OperationLogService
from .settings import SettingsService

# 会话有效期由系统设置 `login_session_ttl_minutes` 提供，不再有模块级常量：
# 同一事实只在一处维护。

TERMINAL_STATUSES = {
    LoginStatus.SUCCESS.value,
    LoginStatus.FAILED.value,
    LoginStatus.EXPIRED.value,
}


class LoginService:
    @staticmethod
    def start(db: Session, payload: LoginStart) -> LoginSession:
        """创建会话并回到等待用户的状态。"""
        spec = get_platform(payload.platform)
        if payload.mode not in spec.login_modes:
            raise HTTPException(
                status_code=400,
                detail=f"{payload.platform} does not support {payload.mode.value} login",
            )

        account = AccountService.get_account(db, payload.account_id)
        if account.platform != payload.platform:
            raise HTTPException(status_code=400, detail="Account does not belong to the given platform")

        session = LoginSession(
            id=str(uuid.uuid4()),
            platform=payload.platform,
            account_id=account.id,
            mode=payload.mode.value,
            status=LoginStatus.AWAITING_USER.value,
            message="请在登录窗口完成登录",
            expires_at=datetime.utcnow()
            + timedelta(minutes=SettingsService.get_int(db, "login_session_ttl_minutes")),
        )
        db.add(session)
        OperationLogService.record(
            db,
            "login.start",
            account_id=account.id,
            message=f"发起 {payload.mode.value} 登录「{account.name}」",
        )
        db.commit()
        db.refresh(session)
        return session

    @staticmethod
    def submit_cookie(db: Session, payload: LoginCookieSubmit) -> LoginSession:
        """接收外部提交的 Cookie。当前不做有效性校验，结果标记为「已保存、未校验」。"""
        session = LoginService.get(db, payload.session_id)
        if session.status in TERMINAL_STATUSES:
            raise HTTPException(status_code=400, detail="Login session already finished")
        # 只有登录窗口发起的会话才接受回传；历史 cookie / manual 会话不再接收
        if session.mode != LoginMode.EXTERNAL.value:
            raise HTTPException(status_code=400, detail="This session does not accept cookies")

        cookies = _parse_cookies(payload.cookie)
        if not cookies:
            raise HTTPException(status_code=400, detail="No cookie found in the submitted text")

        account = AccountService.get_account(db, session.account_id)
        AccountService.save_credential(
            db, account, CredentialPayload(kind=CredentialKind.COOKIE, cookies=cookies)
        )

        # 账号标识为空时用探测结果补上；用户填过的值不被平台返回值覆盖
        resolved = resolve_identity(payload.identity)
        identified = bool(resolved) and not (account.account_identifier or "").strip()
        if identified:
            account.account_identifier = resolved.value

        session.status = LoginStatus.SUCCESS.value
        session.message = "凭据已保存，尚未校验"
        detail = f"凭据已保存（{len(cookies)} 项 Cookie），尚未校验"
        if identified:
            detail += f"；账号标识已自动识别（来源 {resolved.kind}）"
        elif payload.identity is None:
            detail += "；未收到身份候选"
        else:
            detail += "；身份候选未通过校验"
        if not identified and payload.page_endpoints:
            detail += "；页面接口：" + ", ".join(payload.page_endpoints[:6])
        OperationLogService.record(db, "login.submit", account_id=account.id, message=detail)
        db.commit()
        db.refresh(session)
        return session

    @staticmethod
    def fail(db: Session, session_id: str, reason: LoginFailure, message: str) -> LoginSession:
        """外壳侧登录窗口失败或超时时由主进程回报，避免会话停在等待态。"""
        session = LoginService.get(db, session_id)
        if session.status in TERMINAL_STATUSES:
            return session
        session.status = (
            LoginStatus.EXPIRED.value if reason == LoginFailure.EXPIRED else LoginStatus.FAILED.value
        )
        session.failure_reason = reason.value
        session.message = message[:300]
        OperationLogService.record(
            db,
            "login.fail",
            status="failed",
            account_id=session.account_id,
            message=f"{reason.value}: {message}",
        )
        db.commit()
        db.refresh(session)
        return session

    @staticmethod
    def get(db: Session, session_id: str) -> LoginSession:
        """读取会话，顺手把已超时的会话标记为 expired。"""
        session = db.get(LoginSession, session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Login session not found")

        if (
            session.status not in TERMINAL_STATUSES
            and session.expires_at
            and datetime.utcnow() > session.expires_at
        ):
            session.status = LoginStatus.EXPIRED.value
            session.failure_reason = LoginFailure.EXPIRED.value
            session.message = "登录超时，请重新发起"
            OperationLogService.record(
                db,
                "login.fail",
                status="failed",
                account_id=session.account_id,
                message="登录超时",
            )
            db.commit()
            db.refresh(session)
        return session

    @staticmethod
    def cancel(db: Session, session_id: str) -> LoginSession:
        """用户关闭弹窗：置终态，外壳侧据此关闭登录窗口。"""
        session = LoginService.get(db, session_id)
        if session.status in TERMINAL_STATUSES:
            return session
        session.status = LoginStatus.EXPIRED.value
        session.message = "已取消"
        OperationLogService.record(
            db,
            "login.cancel",
            account_id=session.account_id,
            message="用户取消登录",
        )
        db.commit()
        db.refresh(session)
        return session


def _parse_cookies(text: str) -> dict[str, str]:
    """支持 `a=1; b=2` 与 JSON 对象两种写法；解析不到内容时返回空字典。"""
    text = text.strip()
    if not text:
        return {}

    if text.startswith("{"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return {}
        if not isinstance(data, dict):
            return {}
        return {str(key): str(value) for key, value in data.items() if value is not None}

    cookies: dict[str, str] = {}
    for part in text.split(";"):
        if "=" not in part:
            continue
        name, _, value = part.partition("=")
        name = name.strip()
        if name:
            cookies[name] = value.strip()
    return cookies
