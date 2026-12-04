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
import json
import urllib.error
import urllib.request

from ..base import (
    BillingError,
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

TIMEOUT = 20
# 站点按 UA 与 Referer 区分来源；标准库默认 UA 会被拒
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Trae/1.107.1 Chrome/124.0.0.0 Safari/537.36"
)


def fetch_quota(access_token: str, uid: str = "", domain: str | None = None) -> QuotaSummary:
    """查询额度。`uid` 与 `domain` 仅为与 WorkBuddy 适配器保持同一签名，TRAE 不用。"""
    data = _request("GET", QUOTA_URL, access_token, "额度接口")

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


def fetch_checkin_status(access_token: str, uid: str = "", domain: str | None = None) -> CheckinStatus:
    """查询签到状态。"""
    data = _request("GET", CHECKIN_STATUS_URL, access_token, "签到状态接口")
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


def claim_checkin(access_token: str, uid: str = "", domain: str | None = None) -> CheckinResult:
    """执行签到。已签到按结果返回而不是抛错，调用方需要据此更新界面状态。"""
    data = _request("POST", CHECKIN_CLAIM_URL, access_token, "签到接口", body=b"{}")
    code = int(data.get("code") or 0)
    message = str(data.get("message") or data.get("msg") or "")
    credit = _num(data.get("credits")) or _num(data.get("extra_credits"))

    if code == 0:
        # 领取接口在「今天已领过」时也可能返回 200 + code 0，靠这两个标记区分
        already = bool(data.get("already") or data.get("checked_in") or data.get("did_checked_in"))
        return CheckinResult(
            outcome="already" if already else "success",
            credit=None if already else credit,
            message=message or ("今日已签到" if already else "签到成功"),
        )
    raise BillingError(message or f"签到接口业务码 {code}", status=code)


def _request(
    method: str,
    url: str,
    access_token: str,
    label: str,
    body: bytes | None = None,
) -> dict:
    """发请求并解包 JSON。HTTP 401/403 统一映射为「令牌失效」。"""
    if not access_token:
        raise BillingError("账号没有可用令牌，请重新登录", status=401)

    request = urllib.request.Request(
        url,
        method=method,
        data=body,
        headers={
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            "Authorization": f"Cloud-IDE-JWT {access_token}",
        },
    )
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
