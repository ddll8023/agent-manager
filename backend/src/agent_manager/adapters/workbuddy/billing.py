"""
WorkBuddy 额度与签到接口客户端。

三个请求，均对 `copilot.tencent.com`：

1. `POST /billing/meter/get-user-resource-summary` 额度摘要；
2. `POST /v2/billing/meter/checkin-activity-status` 签到活动状态；
3. `POST /v2/billing/meter/daily-checkin` 执行签到。

路径前缀不一致是平台自身的历史遗留：日签在 `/v2/billing` 下，额度摘要在
`/billing` 下。实测 `/v2/billing/meter/get-user-resource-summary` 返回 404，
不要想当然给所有路径加 `/v2`。

请求头按官方插件通道构造：`Authorization: Bearer <access>`、`X-User-Id`、
`X-Domain`、`X-Product: SaaS`、`X-IDE-Type: WorkBuddy`。UA 必须是
`WorkBuddy/<版本>`，浏览器 UA 与标准库默认 UA 都不被接受。

额度窗口的真实结构以 `CreditGroups` 为准：`plan_base` 套餐基础、`plan_bonus`
套餐赠送、`addon` 购买、`benefit` 平台奖励；`TotalCredits` 是四者之和。
落库只写分组，避免汇总行与明细行重复计数。

与 `oauth.py` 一样不引入 HTTP 客户端依赖：调用量小且同步，标准库足够。
"""
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field

BASE_URL = "https://copilot.tencent.com"
TIMEOUT = 20
USER_AGENT = "WorkBuddy/1.0.0"

# 额度摘要不带 /v2，签到接口带；两条路径都实测过，改动前先复测
PATH_SUMMARY = "/billing/meter/get-user-resource-summary"
PATH_CHECKIN_STATUS = "/v2/billing/meter/checkin-activity-status"
PATH_CHECKIN_CLAIM = "/v2/billing/meter/daily-checkin"

# 签到业务码：这些不是失败，而是「今天已经签过 / 不符合条件 / 活动未开放」
CODE_CHECKIN_DONE = 1001
CODE_CHECKIN_INELIGIBLE = 1002
CODE_CHECKIN_INACTIVE = 1003
# 瞬时错误，插件侧按可重试处理
CODE_TRANSIENT = 10000


class BillingError(Exception):
    """额度或签到调用失败。message 可直接作为界面提示。

    `status` 保留 HTTP 状态码或平台业务码，便于调用方区分「凭据失效」与「平台异常」。
    """

    def __init__(self, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


@dataclass(frozen=True)
class CreditGroup:
    """一类积分的额度窗口。平台未返回的数值保持 None，不补 0。"""

    kind: str
    name: str
    total: float | None = None
    remaining: float | None = None
    used: float | None = None
    unit: str | None = None


@dataclass(frozen=True)
class QuotaSummary:
    """一次额度查询的结果。"""

    groups: list[CreditGroup] = field(default_factory=list)
    subscription_name: str | None = None
    is_paid: bool = False


@dataclass(frozen=True)
class CheckinStatus:
    """签到活动的当前状态。`active` 为假表示账号没有可参与的活动。"""

    active: bool = False
    checked_in: bool = False
    streak_days: int | None = None
    daily_credit: float | None = None
    today_credit: float | None = None
    total_credits: float | None = None
    activity_name: str | None = None
    claim_button_text: str | None = None
    start_time: str | None = None
    end_time: str | None = None
    week_progress: list[bool] = field(default_factory=list)


@dataclass(frozen=True)
class CheckinResult:
    """一次签到尝试的结果。

    `outcome` 取值：`success`（本次领取）、`already`（今日已签）、
    `ineligible`（不满足条件）、`inactive`（活动未开放）。
    """

    outcome: str
    credit: float | None = None
    streak_days: int | None = None
    message: str = ""


def fetch_quota(access_token: str, uid: str, domain: str | None) -> QuotaSummary:
    """查询额度摘要。"""
    data = _post(PATH_SUMMARY, access_token, uid, domain, "额度接口")
    groups: list[CreditGroup] = []
    for item in data.get("CreditGroups") or []:
        if not isinstance(item, dict):
            continue
        groups.append(
            CreditGroup(
                kind=str(item.get("Kind") or "unknown"),
                name=str(item.get("Name") or item.get("Kind") or "额度"),
                total=_num(item.get("CycleTotalCapacity")),
                remaining=_num(item.get("CycleRemainCapacity")),
                used=_num(item.get("CycleUsedCapacity")),
                unit=_text(item.get("CapacityUnit")),
            )
        )
    return QuotaSummary(
        groups=groups,
        subscription_name=_text(data.get("SubscriptionPackageName")),
        is_paid=bool(data.get("IsPaidUser")),
    )


def fetch_checkin_status(access_token: str, uid: str, domain: str | None) -> CheckinStatus:
    """查询签到活动状态。"""
    data = _post(PATH_CHECKIN_STATUS, access_token, uid, domain, "签到状态接口")
    progress = data.get("week_progress")
    return CheckinStatus(
        active=bool(data.get("active")),
        # 平台同时返回下划线与驼峰两种写法，取到任一即可
        checked_in=bool(data.get("today_checked_in") or data.get("todayCheckedIn")),
        streak_days=_int(data.get("streak_days")),
        daily_credit=_num(data.get("daily_credit")),
        today_credit=_num(data.get("today_credit")),
        total_credits=_num(data.get("total_credits")),
        activity_name=_text(data.get("activity_name")),
        claim_button_text=_text(data.get("claim_button_text")),
        start_time=_text(data.get("start_time")),
        end_time=_text(data.get("end_time")),
        week_progress=[bool(x) for x in progress] if isinstance(progress, list) else [],
    )


def claim_checkin(access_token: str, uid: str, domain: str | None) -> CheckinResult:
    """执行签到。

    已签到、不满足条件、活动未开放都按结果返回而不是抛错：这三种是签到流程的
    正常分支，调用方需要据此更新状态，不能当异常中断。
    """
    payload = _send(PATH_CHECKIN_CLAIM, access_token, uid, domain, "签到接口")
    code = int(payload.get("code") or 0)
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    message = str(payload.get("msg") or "")

    if code == 0:
        return CheckinResult(
            outcome="success",
            credit=_num(data.get("credit")),
            streak_days=_int(data.get("streak_days")),
            message=str(data.get("message") or message or "签到成功"),
        )
    if code == CODE_CHECKIN_DONE:
        return CheckinResult(outcome="already", message=message or "今日已签到")
    if code == CODE_CHECKIN_INELIGIBLE:
        return CheckinResult(outcome="ineligible", message=message or "当前账号不满足签到条件")
    if code == CODE_CHECKIN_INACTIVE:
        return CheckinResult(outcome="inactive", message=message or "签到活动未开放")
    raise BillingError(message or f"签到接口业务码 {code}", status=code)


def _post(path: str, access_token: str, uid: str, domain: str | None, label: str) -> dict:
    """发请求并解包 `data`；非 0 业务码一律视为失败。"""
    payload = _send(path, access_token, uid, domain, label)
    code = int(payload.get("code") or 0)
    if code != 0:
        raise BillingError(str(payload.get("msg") or f"{label}业务码 {code}"), status=code)
    data = payload.get("data")
    return data if isinstance(data, dict) else {}


def _send(path: str, access_token: str, uid: str, domain: str | None, label: str) -> dict:
    """构造请求并返回原始 JSON，业务码交给调用方判定。"""
    if not access_token:
        raise BillingError("账号没有可用令牌，请重新登录", status=401)
    if not uid:
        raise BillingError("凭据缺少账号 uid，请重新登录", status=401)

    request = urllib.request.Request(
        BASE_URL + path,
        data=b"{}",
        method="POST",
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {access_token}",
            "X-User-Id": uid,
            "X-Domain": domain or "www.workbuddy.cn",
            "X-Product": "SaaS",
            "X-IDE-Type": "WorkBuddy",
            "X-No-User-Id": "true",
            "X-No-Enterprise-Id": "true",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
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


def _num(value: object) -> float | None:
    """平台把数值装在字符串里（如 "766.51000134"）；空值与非数值回落 None。"""
    if value is None or value == "":
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _int(value: object) -> int | None:
    """整数字段，解析失败返回 None，不猜默认值。"""
    if value is None or value == "":
        return None
    try:
        return int(float(value))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _text(value: object) -> str | None:
    """空字符串按「平台未返回」处理，统一成 None。"""
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None
