"""
TRAE 额度与签到接口客户端。

三条接口均直连，鉴权只用 `Authorization: Cloud-IDE-JWT <令牌>`。2026-12-04 实测
确认：额度与签到状态在**只带令牌、不带任何设备头**时返回 200，不需要
`X-Machine-Id` / `X-Device-Id`。这一点与社区实现不一致——那套设备头是为
数据面推理请求准备的，额度与签到不校验。

三个域名分工不同，混用会拿到 404：

- 额度：`GET https://api.trae.com.cn/trae/api/v2/pay/ide_user_ent_usage`
- 签到状态：`GET https://api.trae.cn/trae/api/v2/ug/checkin_credits/status`
- 签到领取：`POST https://api.trae.cn/trae/api/v2/ug/checkin_credits/claim`

注意 `api.trae.com.cn` 与 `api.trae.cn` 是两个站：额度在前者，签到在后者。
两站的鉴权头写法相同，报错也不会指向域名，排查时容易误判成路径写错。

额度返回 `usage_summary.total_amount` / `consumed_amount` 与 `total_balance`，
三者不是同一次计算的结果，直接照抄，不做交叉校验——平台把已用与余额分开维护，
以它给的值为准。

同 WorkBuddy 一样不引入 HTTP 客户端依赖。
"""
import base64
import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
import uuid

from ..base import (
    BillingError,
    PlatformAuth,
    Profile,
    CheckinResult,
    CheckinStatus,
    CreditGroup,
    QuotaSummary,
    to_number as _num,
    to_text as _text,
)

QUOTA_URL = "https://api.trae.com.cn/trae/api/v2/pay/ide_user_ent_usage"
CHECKIN_STATUS_URL = "https://api.trae.cn/trae/api/v2/ug/checkin_credits/status"
CHECKIN_CLAIM_URL = "https://api.trae.cn/trae/api/v2/ug/checkin_credits/claim"
# 用户信息接口在 api.trae.com.cn，且只接受 POST（GET 返回 404 空体）
PROFILE_URL = "https://api.trae.com.cn/cloudide/api/v3/trae/GetUserInfo"

TIMEOUT = 20
# 站点按 UA 与客户端头区分来源；标准库默认 UA 会被拒。
# 这里用桌面客户端形态而不是浏览器形态：签到是写操作，按客户端声明身份更稳。
USER_AGENT = "Trae CN/3.4.3"
APP_ID = "6eefa01c-1036-4c7e-9ca5-d891f63bfcd8"
PLUGIN_CHANNEL = "icube-ai"
IDE_VERSION_CODE = "20260212"
# 领取接口的来源标识：国内版 1、国际版 2。缺该字段时平台报
# 「The submitted order parameters are incorrect」，看起来像参数校验失败，
# 实际是请求体为空；这不是可以靠重试解决的错误。
REQ_SOURCE_CN = 1

# 领取接口会校验设备身份，额度与状态接口不校验。设备标识由 uid 稳定派生，
# 同一账号每次得到相同值——随机机器码会触发设备不一致风控。
DEVICE_BRAND = "Default string"
DEVICE_OS_VERSION = "Windows 11 Pro"


def fetch_quota(auth: PlatformAuth) -> QuotaSummary:
    """查询额度。接口只读，Cookie 与令牌都可鉴权。"""
    data = _request("GET", QUOTA_URL, auth, "额度接口")

    usage = data.get("usage_summary") if isinstance(data.get("usage_summary"), dict) else {}
    total = _num(usage.get("total_amount"))
    used = _num(usage.get("consumed_amount"))
    remaining = _num(data.get("total_balance"))

    groups: list[CreditGroup] = []
    if total is not None or remaining is not None:
        groups.append(
            CreditGroup(
                kind="credit",
                name="积分余额",
                total=total,
                remaining=remaining,
                used=used,
                unit="credits",
            )
        )

    pack = _first_pack(data)
    return QuotaSummary(
        groups=groups,
        # display_desc 实测为「免费」；付费套餐会给套餐名
        subscription_name=_text(pack.get("display_desc")),
        is_paid=_is_paid(data, pack),
    )


def fetch_profile(auth: PlatformAuth) -> Profile:
    """取账号身份。

    平台返回 `ScreenName`（昵称）、真打码的 `NonPlainTextMobile` 与 `UserID`。
    标识按可读性取昵称 → 打码手机 → UserID：昵称可能为空，手机号已由平台打码，
    UserID 是 16 位数字、可读性最差。

    注意 `UserID` 与令牌里的 `data.id` 不是同一个值（实测 2513934666437948 与
    807457981731968），设备头要用后者，这里只回传用于展示的字段。
    """
    data = _request("POST", PROFILE_URL, auth, "用户信息接口", body=b"{}")
    result = data.get("Result") if isinstance(data.get("Result"), dict) else {}
    name = _text(result.get("ScreenName"))
    phone = _text(result.get("NonPlainTextMobile"))
    user_id = str(result.get("UserID") or "")
    return Profile(identifier=name or phone or user_id, uid=user_id, phone_hint=phone)


def fetch_checkin_status(auth: PlatformAuth) -> CheckinStatus:
    """查询签到状态。"""
    data = _request("GET", CHECKIN_STATUS_URL, auth, "签到状态接口")
    credit = _num(data.get("credits"))
    return CheckinStatus(
        active=bool(data.get("enable")),
        # 平台同时给 checked_in 与 did_checked_in，任一为真都算已签
        checked_in=bool(data.get("checked_in") or data.get("did_checked_in")),
        # TRAE 不返回连续天数与签到累计，留空而不是拿别的数字顶替
        streak_days=None,
        daily_credit=credit,
        today_credit=_num(data.get("extra_credits")) or credit,
        total_credits=None,
        activity_name="每日签到",
        claim_button_text="立即领取" if data.get("enable") else None,
        start_time=None,
        end_time=None,
        week_progress=[],
    )


def claim_checkin(auth: PlatformAuth) -> CheckinResult:
    """执行签到。

    平台不直接返回「是否生效」，只在领取后更新状态：因此先查一次状态、领取、
    再查一次，用 `checked_in` 与积分差额共同判定。只看领取接口的 HTTP 200 会
    把「已受理但未到账」当成功。已签到按结果返回而不是抛错，调用方需要据此
    更新界面状态。
    """
    before = _request("GET", CHECKIN_STATUS_URL, auth, "签到状态接口")
    before_credits = _num(before.get("credits")) or 0.0
    if before.get("checked_in") or before.get("did_checked_in"):
        return CheckinResult(outcome="already", message="今日已签到")

    # 领取要校验设备身份；uid 以令牌自带的 data.id 为准，凭据里的
    # platform_uid 可能为空（登录时身份未识别）
    device_uid = auth.uid or _uid_from_token(auth.access_token)
    raw = _request(
        "POST",
        CHECKIN_CLAIM_URL,
        auth,
        "签到接口",
        body=json.dumps({"req_source": REQ_SOURCE_CN}).encode(),
        device_uid=device_uid,
    )

    after = _request("GET", CHECKIN_STATUS_URL, auth, "签到状态接口")
    checked_in = bool(after.get("checked_in") or after.get("did_checked_in"))
    code = raw.get("code")
    if checked_in and code in (0, None):
        # 状态接口的 credits 是「今日可得」而不是余额，签到后不会翻倍，
        # 所以奖励取签到前的值；用差值会得到 0，把真实到账记成「未获得」。
        return CheckinResult(
            outcome="success",
            credit=before_credits or None,
            message=str(raw.get("message") or "签到成功"),
        )
    # 错误文案取领取接口的 message：状态接口的 message 恒为 "success"，
    # 用它兜底会把失败显示成 success
    raise BillingError(
        str(raw.get("message") or "签到未生效"),
        status=code if isinstance(code, int) else 502,
    )


def _request(
    method: str,
    url: str,
    auth: PlatformAuth,
    label: str,
    body: bytes | None = None,
    device_uid: str = "",
) -> dict:
    """发请求并解包 JSON。HTTP 401/403 统一映射为「凭据失效」。

    鉴权优先用会话 Cookie：实测 Cookie 能调通额度、签到状态与领取，且有效期
    远长于访问令牌（令牌只有 8 小时）。令牌作为兜底保留——Cookie 失效时仍可用
    尚未过期的令牌，两个都不可用才报「请重新登录」。
    """
    if not auth.cookies and not auth.access_token:
        raise BillingError("账号没有可用凭据，请重新登录", status=401)

    headers = {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
        # 客户端身份三件套：平台据此判断调用方是否受支持客户端，
        # 与鉴权无关，但缺失时写操作会被拒
        "X-App-Id": APP_ID,
        "x-plugin-channel": PLUGIN_CHANNEL,
        "x-ide-version-code": IDE_VERSION_CODE,
        "X-Request-Id": str(uuid.uuid4()),
    }
    if auth.cookies:
        headers["Cookie"] = "; ".join(f"{key}={value}" for key, value in auth.cookies.items())
    if auth.access_token:
        headers["Authorization"] = f"Cloud-IDE-JWT {auth.access_token}"
        headers["x-ide-token"] = auth.access_token
    if device_uid:
        headers.update(_device_headers(device_uid))

    request = urllib.request.Request(url, method=method, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise BillingError("令牌已失效，请重新登录", status=401) from exc
        raise BillingError(f"{label}返回 HTTP {exc.code}", status=exc.code) from exc
    except urllib.error.URLError as exc:
        raise BillingError(f"无法连接{label}：{exc.reason}") from exc

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BillingError(f"{label}返回内容无法解析") from exc
    if not isinstance(parsed, dict):
        raise BillingError(f"{label}返回结构异常")
    return parsed


def _first_pack(data: dict) -> dict:
    """取第一个权益包，用于展示套餐名；结构欠缺时返回空字典。"""
    packs = data.get("user_entitlement_pack_list")
    if isinstance(packs, list) and packs and isinstance(packs[0], dict):
        return packs[0]
    return {}


def _is_paid(data: dict, pack: dict) -> bool:
    """由套餐名与实付金额判断是否付费；两者都缺失时按免费处理。"""
    name = _text(pack.get("display_desc")) or ""
    if name and "免费" not in name:
        return True
    info = pack.get("entitlement_base_info")
    if isinstance(info, dict):
        amount = _num(info.get("charge_amount"))
        if amount:
            return True
    return False


def _uid_from_token(access_token: str) -> str:
    """从 JWT payload 的 `data.id` 取账号 uid；解不出返回空串。

    设备头由 uid 派生，凭据里的 `platform_uid` 可能为空，因此以令牌自带的
    uid 为准。只读取 `data.id`，不解析也不信任其它字段。
    """
    try:
        segment = access_token.split(".")[1]
        segment += "=" * (-len(segment) % 4)
        payload = json.loads(base64.urlsafe_b64decode(segment))
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        return str(data.get("id") or "")
    except Exception:
        return ""


def _device_headers(uid: str) -> dict[str, str]:
    """按 uid 稳定派生设备头，取值与桌面客户端同形。

    机型与系统版本用固定值：服务端校验的是「同一账号始终同一台设备」，
    而不是真的去核对本机硬件；随机值反而会被判为设备漂移。
    """
    machine_id = hashlib.sha256(f"trae-machine:{uid}".encode()).hexdigest()
    device_id = uid if uid.isdigit() else hashlib.sha256(f"trae-device:{uid}".encode()).hexdigest()[:19]
    return {
        "X-Uid": uid,
        "X-Device-Id": device_id,
        "X-Machine-Id": machine_id,
        "X-Device-Type": "windows",
        "X-Device-Cpu": "Intel",
        "X-Device-Brand": urllib.parse.quote(DEVICE_BRAND),
        "X-Os-Version": urllib.parse.quote(DEVICE_OS_VERSION),
    }
