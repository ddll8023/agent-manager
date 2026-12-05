"""
Qoder CN 额度与签到接口客户端。

Qoder CN 有两套接口，鉴权方式不同：

- OpenAPI（`openapi.qoder.com.cn`）要求 `Authorization: Bearer <job token>`，
  令牌来自 PAT 兑换，本项目不采集 PAT，因此不走这条。
- 网页同源接口（`qoder.com.cn`）只认浏览器登录后的会话 Cookie，本项目的
  external 登录窗口正好保存了这份 Cookie。

本模块只用网页同源接口：

- 额度：`GET /api/v2/me/usages/big_model_credits`
- 签到列表：`GET /sash/api/v1/me/campaigns?clientType=10&forceRefresh=true`
- 签到领取：`POST /sash/api/v1/me/campaigns/{campaignId}/claim`

签到活动只向客户端形态下发：campaigns 与 claim 必须带 `Cosy-ClientType: 10`
与客户端 UA `Qoder`，否则 `campaigns` 返回空列表；额度接口用浏览器形态。

网页控制台会带 `X-CSRF-TOKEN`（页面注入的 `window.csrfToken`）与
`x-requested-with`；本模块在会话 Cookie 存在 `qodercsrftoken` 时用其值发送。
CN 领取实测未带该头也能成功，因此不作为硬条件。

额度响应按三个资源块分组，每块下的 `quota_detail[]` 才是逐包明细：
`limit_value` / `used_value` / `remaining_value`。本项目按「套餐额度 /
资源包 / 组织资源包」三类汇总落快照，不保留逐包行——现有快照表没有包名与
到期时间字段，强行落行会丢信息。

签到是活动制：`actionType == "CLAIM_BENEFIT"` 且 `claimStatus == "CLAIMABLE"`
的行才是当轮可领项；领取接口幂等，重复领取返回 `replayed: true` 或 HTTP 409。

与其它平台适配器一样不引入 HTTP 客户端依赖。
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from ..base import (
    BillingError,
    CheckinResult,
    CheckinStatus,
    CreditGroup,
    PlatformAuth,
    Profile,
    QuotaSummary,
    to_number as _num,
    to_text as _text,
)

WEB_BASE = "https://qoder.com.cn"
QUOTA_DETAIL_PATH = "/api/v2/me/usages/big_model_credits"
CAMPAIGNS_PATH = "/sash/api/v1/me/campaigns?clientType=10&forceRefresh=true"
CLAIM_PATH = "/sash/api/v1/me/campaigns/{campaign_id}/claim"

TIMEOUT = 20
# 网页接口按浏览器来源判断；用桌面客户端 UA 反而会被当作非浏览器请求
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
# 签到活动只下发给客户端形态；网页 UA 会得到空 campaigns 列表
DESKTOP_UA = "Qoder"

# 网页额度响应的三个资源块 → 本项目落库分组
_QUOTA_GROUPS = (
    ("plan_quota", "qoder_plan", "套餐额度"),
    ("resource_package_quota", "qoder_addon", "资源包"),
    ("dedicated_resource_package_quota", "qoder_org", "组织资源包"),
)


def fetch_quota(auth: PlatformAuth) -> QuotaSummary:
    """查询额度，按三个资源块汇总。"""
    data = _request("GET", QUOTA_DETAIL_PATH, auth, "额度接口")

    groups: list[CreditGroup] = []
    for key, kind, name in _QUOTA_GROUPS:
        group = _quota_group(data, key, kind, name)
        if group is not None:
            groups.append(group)

    # 网页明细不带套餐名与付费标记，留空而不是猜
    return QuotaSummary(groups=groups)


def fetch_profile(auth: PlatformAuth) -> Profile:
    """取账号标识。

    网页额度接口返回 `user_id`，没有昵称与邮箱；这里只回传 uid。登录提交时
    页面探测到的邮箱/昵称优先，uid 只作为账号标识的兜底。
    """
    data = _request("GET", QUOTA_DETAIL_PATH, auth, "账号信息接口", timeout=8)
    uid = _text(data.get("user_id")) or ""
    return Profile(identifier=uid, uid=uid)


def fetch_checkin_status(auth: PlatformAuth) -> CheckinStatus:
    """查询签到活动状态。

    只把 `CLAIM_BENEFIT` 活动当作签到；同一列表里还有 `VIEW_DETAILS` 这类
    展示活动，按状态挑会把它们误当成可领项。
    """
    data = _request("GET", CAMPAIGNS_PATH, auth, "签到状态接口", desktop=True)
    campaigns = data.get("campaigns") if isinstance(data.get("campaigns"), list) else []
    benefits = [
        campaign
        for campaign in campaigns
        if isinstance(campaign, dict) and campaign.get("actionType") == "CLAIM_BENEFIT"
    ]
    claimable = [campaign for campaign in benefits if campaign.get("claimStatus") == "CLAIMABLE"]

    amounts = [_num(_benefit(campaign).get("amount")) for campaign in benefits]
    known_amounts = [amount for amount in amounts if amount is not None]
    daily_credit = round(sum(known_amounts), 2) if known_amounts else None

    return CheckinStatus(
        active=bool(benefits),
        checked_in=bool(benefits) and not claimable,
        # Qoder 不返回连续天数与累计签到
        streak_days=None,
        daily_credit=daily_credit,
        today_credit=daily_credit,
        total_credits=None,
        activity_name="每日签到" if benefits else None,
        claim_button_text="立即领取" if claimable else None,
        start_time=_edge_time(benefits, ("startAt", "start_at", "startTime", "start_time"), min),
        end_time=_edge_time(benefits, ("endAt", "end_at", "endTime", "end_time"), max),
        week_progress=[],
    )


def claim_checkin(auth: PlatformAuth) -> CheckinResult:
    """领取当轮所有可领的签到奖励。

    已签到、无活动都按结果返回而不是抛错：这两类是签到流程的正常分支，
    调用方需要据此更新界面状态。
    """
    data = _request("GET", CAMPAIGNS_PATH, auth, "签到状态接口", desktop=True)
    campaigns = data.get("campaigns") if isinstance(data.get("campaigns"), list) else []
    benefits = [
        campaign
        for campaign in campaigns
        if isinstance(campaign, dict) and campaign.get("actionType") == "CLAIM_BENEFIT"
    ]
    if not benefits:
        return CheckinResult(outcome="inactive", message="当前没有可参与的签到活动")

    claimable = [campaign for campaign in benefits if campaign.get("claimStatus") == "CLAIMABLE"]
    if not claimable:
        return CheckinResult(outcome="already", message="今日已签到")

    claimed_amount = 0.0
    claimed_count = 0
    already_count = 0
    errors: list[str] = []

    for campaign in claimable:
        campaign_id = str(campaign.get("campaignId") or "").strip()
        if not campaign_id:
            continue
        path = CLAIM_PATH.format(campaign_id=urllib.parse.quote(campaign_id, safe=""))
        try:
            payload = _request("POST", path, auth, "签到接口", body=b"{}", desktop=True)
        except BillingError as exc:
            if exc.status == 409:
                already_count += 1
                continue
            errors.append(exc.message)
            continue

        if payload.get("replayed") is True:
            already_count += 1
            continue
        if str(payload.get("result") or "").upper() == "ALREADY_CLAIMED":
            already_count += 1
            continue

        claimed_count += 1
        amount = _num(_benefit(payload).get("amount"))
        if amount is None:
            amount = _num(_benefit(campaign).get("amount"))
        if amount is not None:
            claimed_amount += amount

    if claimed_count:
        message = "签到成功"
        if claimed_amount:
            message += f"，领取 {claimed_amount:g} Credits"
        if errors:
            message += f"；{len(errors)} 个活动领取失败"
        return CheckinResult(
            outcome="success",
            credit=round(claimed_amount, 2) if claimed_amount else None,
            message=message,
        )
    if already_count:
        return CheckinResult(outcome="already", message="今日已签到")

    raise BillingError(errors[0] if errors else "签到未生效")


def _quota_group(
    data: dict, key: str, kind: str, name: str
) -> CreditGroup | None:
    """把一个资源块的逐包明细汇总成一行；块缺失或全为 0 时返回 None。"""
    block = data.get(key)
    rows = block.get("quota_detail") if isinstance(block, dict) else None
    if not isinstance(rows, list):
        return None

    valid_rows = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        limit = _num(row.get("limit_value"))
        if limit is None or limit <= 0:
            continue
        valid_rows.append((row, limit))
    if not valid_rows:
        return None

    total = round(sum(limit for _, limit in valid_rows), 2)
    used_values = [_num(row.get("used_value")) for row, _ in valid_rows]
    remaining_values = [_num(row.get("remaining_value")) for row, _ in valid_rows]
    used = None if any(value is None for value in used_values) else round(sum(used_values), 2)
    remaining = (
        None
        if any(value is None for value in remaining_values)
        else round(sum(remaining_values), 2)
    )
    return CreditGroup(
        kind=kind,
        name=name,
        total=total,
        remaining=remaining,
        used=used,
        unit="credits",
    )


def _benefit(campaign: dict) -> dict:
    """取活动附带奖励；结构缺失时返回空字典。"""
    benefit = campaign.get("benefit")
    return benefit if isinstance(benefit, dict) else {}


def _edge_time(campaigns: list[dict], keys: tuple[str, ...], pick) -> str | None:
    """取所有签到活动里最早/最晚的时间，统一转成 UTC ISO 串。"""
    values = []
    for campaign in campaigns:
        for key in keys:
            value = _time_text(campaign.get(key))
            if value:
                values.append(value)
                break
    return pick(values) if values else None


def _time_text(value: object) -> str | None:
    """接受秒/毫秒时间戳与 ISO 串；解析不出时返回 None，不猜当前时间。"""
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            value = float(text)
        except ValueError:
            return text
    if isinstance(value, (int, float)):
        if value <= 0:
            return None
        seconds = value / 1000 if value > 1_000_000_000_000 else value
        try:
            return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except (OverflowError, OSError, ValueError):
            return None
    return None


def _request(
    method: str,
    path: str,
    auth: PlatformAuth,
    label: str,
    body: bytes | None = None,
    timeout: int = TIMEOUT,
    desktop: bool = False,
) -> dict:
    """发请求并解包 JSON。网页接口只认 Cookie，令牌在这里无效。

    `desktop=True` 用于签到活动：平台只向客户端形态下发每日领取活动，
    带 `Cosy-ClientType: 10` 与客户端 UA 才拿得到；额度接口用浏览器形态。
    """
    if not auth.cookies:
        raise BillingError("账号没有可用凭据，请重新登录", status=401)

    headers = {
        "Accept": "application/json, text/plain, */*",
        "User-Agent": DESKTOP_UA if desktop else USER_AGENT,
        "Cookie": "; ".join(f"{key}={value}" for key, value in auth.cookies.items()),
        "x-requested-with": "XMLHttpRequest",
        "Referer": WEB_BASE + "/account/usage",
    }
    if desktop:
        headers["Cosy-ClientType"] = "10"
        headers["Accept-Language"] = "zh-CN"
    csrf = _csrf_token(auth.cookies)
    if csrf:
        headers["X-CSRF-TOKEN"] = csrf
    if method == "POST":
        headers["Content-Type"] = "application/json"
        headers["Origin"] = WEB_BASE

    request = urllib.request.Request(
        WEB_BASE + path, method=method, data=body, headers=headers
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise BillingError(
                "Qoder CN 登录会话已失效或请求被拒绝，请重新登录", status=401
            ) from exc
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


def _csrf_token(cookies: dict[str, str]) -> str:
    """取 CSRF 令牌；Cookie 名大小写不统一时逐个比对。"""
    for key, value in cookies.items():
        if key.lower() in ("qodercsrftoken", "qoder_csrf_token"):
            return value
    return ""
