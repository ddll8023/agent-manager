"""
平台定义：登录方式与平台能力的唯一声明处。

平台差异（支持哪些登录方式、能否查额度或签到）集中在这里，账号服务与
界面按声明取用，不按平台名散落分支。新增平台时先登记，再让调用方按声明
分支；平台专属逻辑追加同名子包，其能力必须与这里的声明一致。

`capabilities` 是「平台自身具备什么」，来自产品文档与站点观察，属于声明；
`verified_capabilities` 是「本机实测通过什么」，只能由真实调用成功来填。
两者必须分开：把声明当实现用，界面就会渲染出必然失败的按钮。

`login_modes` 已被 `/accounts/platforms` 与登录弹窗消费。能力现状：WorkBuddy 三项、
TRAE 的 quota / checkin 与 Qoder CN 的三项均已本机实测。

本模块同时承载平台调用的共用模型（`PlatformAuth`、`QuotaSummary`、
`CheckinStatus`、`CheckinResult`、`Profile`）与数值解析工具：适配器把各自响应
归一化到这里定义的结构，服务层因此不按平台名分支。
"""
from dataclasses import dataclass, field
from enum import Enum

from fastapi import HTTPException


class LoginMode(str, Enum):
    """账号接入方式。

    - `oauth`：平台插件授权。后端创建授权、外壳打开登录页、后端轮询换 token。
      能同时拿到令牌与账号身份，WorkBuddy 走这条。
    - `external`：外壳开窗口登录后回传 Cookie，只有令牌不可用时才用；TRAE 与 Qoder CN 走这条。

    manual（手工粘贴凭据）与 cookie（用户自行粘贴浏览器 Cookie）已停用；
    `login_sessions.mode` 存字符串，历史记录的 manual / cookie 由
    `LoginRead.mode` 按字符串读回，不做枚举校验。
    """
    OAUTH = "oauth"
    EXTERNAL = "external"


class PlatformCapability(str, Enum):
    """平台自身具备的能力；未声明即视为不具备，调用方据此降级而不是报错。"""
    LOGIN = "login"
    QUOTA = "quota"
    CHECKIN = "checkin"


@dataclass(frozen=True)
class PlatformSpec:
    """单个平台的静态声明。frozen 防止运行期被改写，避免声明与实现漂移。"""

    key: str
    display_name: str
    login_modes: tuple[LoginMode, ...]
    capabilities: frozenset[PlatformCapability]
    # 已在本机实测通过的能力；空集表示全部未验证，调用方按不具备处理
    verified_capabilities: frozenset[PlatformCapability] = frozenset()
    login_url: str | None = None


PLATFORMS: dict[str, PlatformSpec] = {
    "WorkBuddy": PlatformSpec(
        key="WorkBuddy",
        display_name="WorkBuddy",
        # 插件授权：一次拿到令牌与账号身份，额度与签到后续复用同一令牌
        login_modes=(LoginMode.OAUTH,),
        capabilities=frozenset({
            PlatformCapability.LOGIN,
            PlatformCapability.QUOTA,
            PlatformCapability.CHECKIN,
        }),
        # 三条链路均在本机实测通过：插件授权取令牌与身份、额度摘要、签到状态与领取
        verified_capabilities=frozenset({
            PlatformCapability.LOGIN,
            PlatformCapability.QUOTA,
            PlatformCapability.CHECKIN,
        }),
        login_url="https://www.workbuddy.cn",
    ),
    "TRAE": PlatformSpec(
        key="TRAE",
        display_name="TRAE Agent",
        # Trae 网页端用 sessionid 会话，手机号/邮箱登录后由浏览器持有，走登录窗口采集
        login_modes=(LoginMode.EXTERNAL,),
        capabilities=frozenset({
            PlatformCapability.LOGIN,
            PlatformCapability.QUOTA,
            PlatformCapability.CHECKIN,
        }),
        # 三项均在本机实测（2026-12-04）：额度与状态只带 Cloud-IDE-JWT，
        # 领取另需按 uid 派生的设备头与 req_source
        verified_capabilities=frozenset({
            PlatformCapability.QUOTA,
            PlatformCapability.CHECKIN,
        }),
        # 首页的登录按钮会跳 /api/login，该地址是客户端唤起链接（网页访问 404），
        # 窗口必须直接加载网页登录页
        login_url="https://www.trae.cn/login",
    ),
    "Qoder CN": PlatformSpec(
        key="Qoder CN",
        display_name="Qoder CN",
        # 额度与签到走网页同源接口，只认登录窗口保存的会话 Cookie
        login_modes=(LoginMode.EXTERNAL,),
        capabilities=frozenset({
            PlatformCapability.LOGIN,
            PlatformCapability.QUOTA,
            PlatformCapability.CHECKIN,
        }),
        # 三条链路均在本机实测（2026-12-05）：登录、额度明细、签到状态与领取
        verified_capabilities=frozenset({
            PlatformCapability.LOGIN,
            PlatformCapability.QUOTA,
            PlatformCapability.CHECKIN,
        }),
        login_url="https://qoder.com.cn/users/sign-in",
    ),
}


def get_platform(key: str) -> PlatformSpec:
    """按平台标识取声明；未登记的标识直接拒绝，避免账号落到没有适配器的平台上。"""
    spec = PLATFORMS.get(key)
    if spec is None:
        raise HTTPException(status_code=400, detail=f"Unsupported platform: {key}")
    return spec


def list_platforms() -> list[PlatformSpec]:
    """按登记顺序返回全部平台，供界面渲染选项。"""
    return list(PLATFORMS.values())


# ---------------------------------------------------------------------------
# 平台调用的共用返回模型
#
# 额度与签到是跨平台概念：不同平台的接口结构差异很大，但落库与展示需要的
# 是同一组字段。适配器负责把各自响应归一化到这里定义的结构，服务层因此
# 不需要按平台名分支。新增平台时实现同名函数返回这些类型即可。
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PlatformAuth:
    """调用平台接口所需的凭据载体。

    各平台用法不同：WorkBuddy 只要 `access_token` 与 `domain`；TRAE 优先用
    `cookies`（会话 Cookie 长期有效，实测可直接调通额度与签到），令牌作兜底。
    参数收敛成一个对象，避免每个客户端各自涨参数、调用方靠位置猜含义。
    """

    access_token: str = ""
    cookies: dict[str, str] = field(default_factory=dict)
    uid: str = ""
    domain: str | None = None


@dataclass(frozen=True)
class Profile:
    """平台返回的账号身份。字段为空表示平台未提供。

    `identifier` 是可直接展示的账号标识，由适配器按各平台的可读性排序选取；
    `uid` 是平台内部标识，仅用于设备头等调用，不直接展示。
    """

    identifier: str = ""
    uid: str = ""
    phone_hint: str | None = None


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


def to_number(value: object) -> float | None:
    """平台常把数值装在字符串里（"766.51000134"）；空值与非数值回落 None。

    不返回 0：0 与「平台未返回」在界面上语义完全不同，混用会让额度失去可信度。
    """
    if value is None or value == "":
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def to_int(value: object) -> int | None:
    """整数解析，失败返回 None，不猜默认值。"""
    if value is None or value == "":
        return None
    try:
        return int(float(value))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def to_text(value: object) -> str | None:
    """空字符串按「平台未返回」处理，统一成 None。"""
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None
