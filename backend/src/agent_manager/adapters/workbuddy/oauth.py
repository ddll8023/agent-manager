"""
WorkBuddy 插件授权（OAuth）客户端。

三条请求构成完整链路，均对 `copilot.tencent.com`：

1. `POST /v2/plugin/auth/state?platform=workbuddy` 创建授权，返回 `state` 与登录页地址；
2. `GET  /v2/plugin/auth/token?state=…` 换取令牌，未完成时返回业务码 11217；
3. `GET  /v2/plugin/login/account?state=…` 用令牌取账号身份（`nickname` / `phoneNumber` / `uid`）。

刻意不引入 HTTP 客户端依赖：项目只用到三个同步 GET/POST，标准库足够，
且这些调用发生在请求线程里，不构成性能瓶颈。

该通道属于官方插件接口，第三方复用存在条款与稳定性风险；失败时由调用方
降级，不在本模块做重试风暴。
"""
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://copilot.tencent.com"
TIMEOUT = 15

# 登录页要求带上客户端版本与会话标识；缺这两个参数时页面会直接报「登录失败」。
# 版本号只用于展示与区分来源，取本项目版本即可。
CLIENT_VERSION = "0.1.0"

# 创建授权时平台要求显式声明「本次请求不带用户与租户上下文」
NO_CONTEXT_HEADERS = {
    "X-No-Authorization": "true",
    "X-No-User-Id": "true",
    "X-No-Enterprise-Id": "true",
    "X-No-Department-Info": "true",
}

# 业务码：用户还没在登录页完成授权，属于「稍后再试」而不是失败
CODE_NOT_READY = 11217


class OAuthError(Exception):
    """授权链路失败。message 可直接作为界面提示。"""

    def __init__(self, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


class Authorization:
    """一次待完成的授权：state 用于换取令牌，auth_url 交给外壳打开。"""

    __slots__ = ("state", "auth_url")

    def __init__(self, state: str, auth_url: str) -> None:
        self.state = state
        self.auth_url = auth_url


def create_authorization() -> Authorization:
    """创建授权并返回登录页地址。"""
    data = _request("POST", f"/v2/plugin/auth/state?platform=workbuddy", NO_CONTEXT_HEADERS, {})
    state = data.get("state")
    auth_url = data.get("authUrl")
    if not isinstance(state, str) or not isinstance(auth_url, str) or not auth_url.startswith("https://"):
        raise OAuthError("授权接口返回结构异常")
    return Authorization(state, _decorate(auth_url))


def _decorate(auth_url: str) -> str:
    """补上登录页要求的客户端参数。

    参考实现会在授权地址上追加 `version` 与 `loginSessionId`；缺这两个参数时
    页面直接渲染「登录失败」，而轮询侧看不出任何异常，所以必须在这里补。
    """
    parsed = urllib.parse.urlsplit(auth_url)
    query = dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True))
    query.setdefault("version", CLIENT_VERSION)
    query.setdefault("loginSessionId", secrets.token_hex(16))
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urllib.parse.urlencode(query), parsed.fragment)
    )


def fetch_token(state: str) -> dict | None:
    """换取令牌。用户尚未完成授权时返回 None，其余错误抛出。"""
    try:
        data = _request("GET", f"/v2/plugin/auth/token?state={_quote(state)}", {})
    except OAuthError as exc:
        if exc.status == CODE_NOT_READY:
            return None
        raise
    return data if data.get("accessToken") else None


def fetch_account(state: str, access_token: str, domain: str | None) -> dict:
    """用令牌取账号身份。"""
    headers = {
        "Authorization": f"Bearer {access_token}",
        "X-Domain": domain or "www.workbuddy.cn",
        "X-No-User-Id": "true",
        "X-No-Enterprise-Id": "true",
    }
    return _request("GET", f"/v2/plugin/login/account?state={_quote(state)}", headers)


def _quote(value: str) -> str:
    return urllib.parse.quote(value, safe="")


def _request(method: str, path: str, headers: dict[str, str], body: dict | None = None) -> dict:
    """发请求并解包统一结构。

    `code` 为 0 时返回 data；11217 以 OAuthError 抛出但 status 保留业务码，
    便于调用方区分「未完成」与「失败」。
    """
    payload = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        BASE_URL + path,
        data=payload,
        method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            **headers,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise OAuthError(f"授权接口返回 HTTP {exc.code}", status=exc.code) from exc
    except urllib.error.URLError as exc:
        raise OAuthError(f"无法连接授权接口：{exc.reason}") from exc

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise OAuthError("授权接口返回内容无法解析") from exc

    code = int(parsed.get("code") or 0)
    if code == 0:
        data = parsed.get("data")
        return data if isinstance(data, dict) else {}
    if code == CODE_NOT_READY:
        raise OAuthError("等待用户在登录页完成授权", status=CODE_NOT_READY)
    raise OAuthError(str(parsed.get("msg") or f"授权接口业务码 {code}"))
