"""
登录会话编排。

会话是状态机：`pending → awaiting_user → (verifying) → success / failed / expired`。
凭据只在这里写入一次，且统一经 `AccountService.save_credential()`，不直接操作
credentials 表。

两条通道：

- `oauth`（WorkBuddy）：后端创建授权拿登录页地址，外壳打开它，用户完成后由
  本模块轮询换 token，并顺带取回账号身份。一条通道同时解决「凭据是谁的」。
- `external`（TRAE、Qoder CN）：外壳开分区窗口登录，主进程回传会话 Cookie 到
  `/logins/submit`。TRAE 的完成判定除 Cookie 外还认页面存储里的 JWT，回传内容
  因此可能带 `access_token` 与 `cookie_expires_at`；标识与打码手机号由
  `GetUserInfo` 取回，并覆盖历史值。Qoder CN 只回传 Cookie，账号 uid 由网页
  额度接口尽力回填，页面探测到的邮箱/昵称优先。

手工录入凭据与用户自行粘贴 Cookie 的入口均已停用。后端不启动浏览器，
只在外壳打开登录页后做服务端轮询。
"""
import json
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..adapters.base import BillingError, LoginMode, PlatformAuth, get_platform
from ..adapters.qoder import billing as qoder_billing
from ..adapters.trae import billing as trae_billing
from ..adapters.workbuddy import oauth as workbuddy_oauth
from ..models.account import Account
from ..models.login_session import LoginSession
from ..schemas.credential import CredentialKind, CredentialPayload, OAuthTokens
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

        ttl = timedelta(minutes=SettingsService.get_int(db, "login_session_ttl_minutes"))
        oauth_state: str | None = None
        auth_url: str | None = None
        message = "请在登录窗口完成登录"

        if payload.mode == LoginMode.OAUTH:
            if payload.platform != "WorkBuddy":
                raise HTTPException(status_code=400, detail=f"{payload.platform} has no OAuth flow")
            try:
                authorization = workbuddy_oauth.create_authorization()
            except workbuddy_oauth.OAuthError as exc:
                raise HTTPException(status_code=502, detail=exc.message) from exc
            oauth_state = authorization.state
            auth_url = authorization.auth_url
            message = "在打开的页面完成登录，完成后自动保存"

        session = LoginSession(
            id=str(uuid.uuid4()),
            platform=payload.platform,
            account_id=account.id,
            mode=payload.mode.value,
            status=LoginStatus.AWAITING_USER.value,
            message=message,
            oauth_state=oauth_state,
            expires_at=datetime.utcnow() + ttl,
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
        # 仅本次响应使用：登录页地址不落库，前端拿到后交给外壳打开
        session.auth_url = auth_url  # type: ignore[attr-defined]
        return session

    @staticmethod
    def submit_cookie(db: Session, payload: LoginCookieSubmit) -> LoginSession:
        """接收 external 通道（窗口登录）回传的 Cookie 并落库。

        oauth 通道不经过这里：它的令牌与身份由 `_advance_oauth` 换取并写入。
        当前不做有效性校验，结果标记为「已保存、未校验」。
        """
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

        # Qoder CN 的账号 uid 只能从网页接口取；失败不影响凭据保存，只留日志
        qoder_profile = None
        profile_note = ""
        if account.platform == "Qoder CN" and cookies:
            try:
                qoder_profile = qoder_billing.fetch_profile(PlatformAuth(cookies=cookies))
            except BillingError as exc:
                profile_note = f"账号信息查询失败：{exc.message}"

        # 身份查询期间用户可能已取消或会话已超时；已进入终态时不再保存凭据，
        # 也不把状态改回 success
        db.refresh(session)
        if session.status in TERMINAL_STATUSES:
            return session

        # 有访问令牌时以令牌为主凭据：TRAE 的数据面鉴权走 Cloud-IDE-JWT，会话
        # Cookie 里没有该值，只能从页面存储取。Cookie 一并保留——令牌通常只有
        # 数小时有效期，过期后要靠会话重新换，删掉它就得让用户重登一次。
        token = (payload.access_token or "").strip()
        if token:
            # 凭据的真实可用期取两者较晚的一个：令牌过期后仍可靠 Cookie 调通，
            # 界面按令牌显示会让用户以为凭据已失效
            expires_at = _latest(_as_utc(payload.access_token_expires_at), _as_utc(payload.cookie_expires_at))
            expires_in = (
                max(0, int((expires_at - datetime.utcnow()).total_seconds())) if expires_at else None
            )
            AccountService.save_credential(
                db,
                account,
                CredentialPayload(
                    kind=CredentialKind.TOKEN,
                    cookies=cookies,
                    oauth=OAuthTokens(access_token=token, expires_in=expires_in or None),
                    platform_uid=(payload.identity.uid if payload.identity else None),
                    expires_at=expires_at,
                ),
            )
        else:
            AccountService.save_credential(
                db,
                account,
                CredentialPayload(
                    kind=CredentialKind.COOKIE,
                    cookies=cookies,
                    platform_uid=((qoder_profile.uid or None) if qoder_profile else None),
                    expires_at=_as_utc(payload.cookie_expires_at),
                ),
            )

        # TRAE 的账号标识只能从平台接口取：窗口抓到的数据里没有昵称，
        # 而库里可能留着误抓时期写入的历史值，因此以平台返回为准覆盖
        if account.platform == "TRAE" and cookies:
            identity_note = _apply_trae_profile(account, cookies, token)
        else:
            identity_note = ""

        # 账号标识为空时用探测结果补上；用户填过的值不被平台返回值覆盖。
        # Qoder CN 的页面探测常拿不到可读身份，此时用网页接口返回的 uid 兜底。
        resolved = resolve_identity(payload.identity)
        identified = False
        identity_source = ""
        if bool(resolved) and not (account.account_identifier or "").strip():
            account.account_identifier = resolved.value
            identified = True
            identity_source = resolved.kind
        if (
            not identified
            and qoder_profile
            and qoder_profile.identifier
            and not (account.account_identifier or "").strip()
        ):
            account.account_identifier = qoder_profile.identifier
            identified = True
            identity_source = "qoder-uid"

        session.status = LoginStatus.SUCCESS.value
        session.message = "凭据已保存，尚未校验"
        detail = f"凭据已保存（{len(cookies)} 项 Cookie"
        detail += "，含访问令牌）" if token else "）"
        detail += "，尚未校验"
        if identified:
            detail += f"；账号标识已自动识别（来源 {identity_source}）"
        elif payload.identity is None:
            detail += "；未收到身份候选"
        else:
            detail += "；身份候选未通过校验"
        if not identified and payload.diagnostics:
            detail += "；诊断：" + " | ".join(payload.diagnostics[:6])
        # 令牌探测与身份识别无关：它决定后续能否用该凭据调平台接口，
        # 无论身份是否识别成功都要留痕，否则下次只能重登一次才能重建判断依据
        token_probes = list(dict.fromkeys(  # 同一键可能被探测多次，去重后再入日志
            item for item in (payload.diagnostics or []) if item.startswith("token-probe:")
        ))
        if token_probes:
            detail += "；" + " | ".join(token_probes[:2])
        if profile_note:
            detail += f"；{profile_note}"
        elif qoder_profile and qoder_profile.uid:
            detail += "；平台账号 uid 已回填"
        if identity_note:
            detail += f"；{identity_note}"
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

        # oauth 会话的推进放在读取时做：前端只轮询 /logins/poll，协议细节留在后端
        if (
            session.status == LoginStatus.AWAITING_USER.value
            and session.mode == LoginMode.OAUTH.value
            and session.oauth_state
        ):
            LoginService._advance_oauth(db, session)
        return session

    @staticmethod
    def _advance_oauth(db: Session, session: LoginSession) -> None:
        """轮询授权结果：换到令牌就把凭据与身份一次写入。

        前端每 2 秒调一次，因此「用户还没完成」必须静默返回；只有真正的
        接口失败才落终态，避免一次网络抖动把会话判死。
        """
        state = session.oauth_state or ""
        try:
            token = workbuddy_oauth.fetch_token(state)
        except workbuddy_oauth.OAuthError as exc:
            if exc.transient:
                # 网络抖动或平台 5xx：保持等待，由会话有效期兜底。一次抖动就
                # 落终态会让用户被迫重走一遍授权页。
                return
            # 网络调用期间用户可能已取消或会话已超时，写终态前以库内状态为准
            db.refresh(session)
            if session.status in TERMINAL_STATUSES:
                return
            session.status = LoginStatus.FAILED.value
            session.failure_reason = LoginFailure.NETWORK.value
            session.message = exc.message
            OperationLogService.record(
                db,
                "login.fail",
                status="failed",
                account_id=session.account_id,
                message=f"oauth: {exc.message}",
            )
            db.commit()
            return

        if token is None:
            return

        access_token = str(token.get("accessToken") or "")
        if not access_token:
            return

        domain = token.get("domain")
        identity_error = ""
        try:
            account_info = workbuddy_oauth.fetch_account(state, access_token, domain)
        except workbuddy_oauth.OAuthError as exc:
            # 身份取不到不影响凭据落库，但原因要留在日志里，否则只能看到「未识别」
            account_info = {}
            identity_error = exc.message

        account = AccountService.get_account(db, session.account_id)
        # 取身份期间用户可能已取消或会话已超时；已进入终态时不再保存凭据、
        # 也不把状态改回 success，否则取消操作会被后到的轮询覆盖
        db.refresh(session)
        if session.status in TERMINAL_STATUSES:
            return
        expires_in = int(token.get("expiresIn") or 0)
        AccountService.save_credential(
            db,
            account,
            CredentialPayload(
                kind=CredentialKind.OAUTH,
                oauth=OAuthTokens(
                    access_token=access_token,
                    refresh_token=token.get("refreshToken"),
                    token_type=token.get("tokenType"),
                    domain=domain,
                    expires_in=expires_in or None,
                ),
                platform_uid=account_info.get("uid"),
                expires_at=(
                    datetime.utcnow() + timedelta(seconds=expires_in) if expires_in else None
                ),
            ),
        )

        identifier = str(
            account_info.get("nickname")
            or account_info.get("phoneNumber")
            or account_info.get("uid")
            or ""
        ).strip()
        identified = bool(identifier) and not (account.account_identifier or "").strip()
        if identified:
            account.account_identifier = identifier

        # 手机号单独存打码值：平台账号多以手机号注册，昵称可能只是随机串，
        # 列表里有手机号后段才容易分辨是谁的号
        phone = str(account_info.get("phoneNumber") or "").strip()
        if phone:
            account.phone_hint = _mask_phone(phone)

        session.status = LoginStatus.SUCCESS.value
        session.message = "授权成功，凭据已保存"
        detail = "OAuth 授权成功，令牌已保存"
        if identified:
            detail += "；账号标识已自动识别"
        elif identity_error:
            detail += f"；取身份失败：{identity_error}"
        else:
            detail += "；账号接口未返回可读身份"
        OperationLogService.record(db, "login.submit", account_id=account.id, message=detail)
        db.commit()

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


def _mask_phone(value: str) -> str:
    """手机号打码：保留前 3 位与后 4 位，中间固定四个星号。"""
    digits = "".join(char for char in value if char.isdigit())
    if len(digits) < 8:
        return ""
    return f"{digits[:3]}****{digits[-4:]}"


def _apply_trae_profile(account: Account, cookies: dict[str, str], token: str) -> str:
    """用 TRAE 用户信息接口补账号标识与打码手机号，返回可写入日志的说明。

    该字段是系统专写，历史值来自 Cookie 误抓时期，必然不可信；因此这里覆盖而不是
    「仅在为空时写入」。查询失败不影响凭据保存，只把原因写进日志。
    """
    try:
        profile = trae_billing.fetch_profile(PlatformAuth(access_token=token, cookies=cookies))
    except BillingError as exc:
        return f"身份查询失败：{exc.message}"

    if not profile.identifier:
        return "平台未返回可读标识"
    account.account_identifier = profile.identifier
    if profile.phone_hint:
        account.phone_hint = profile.phone_hint
    return f"账号标识已按平台更新为 {profile.identifier}"


def _latest(*values: datetime | None) -> datetime | None:
    """取最晚的一个非空时间；全部为空时返回 None。"""
    present = [value for value in values if value is not None]
    return max(present) if present else None


def _as_utc(value: datetime | None) -> datetime | None:
    """把带时区的过期时间统一成 naive UTC，与库内时间列口径一致。

    前端从 JWT 的 exp 解析出的是带 Z 的 ISO 串，直接入库会与其它 naive 时间
    混用，比较时按本地时区解释，导致有效期判断差 8 小时。
    """
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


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
