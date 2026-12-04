"""
平台定义：登录方式与平台能力的唯一声明处。

平台差异（支持哪些登录方式、能否查额度或签到）集中在这里，账号服务与
界面按声明取用，不按平台名散落分支。新增平台时先登记，再让调用方按声明
分支；平台专属逻辑追加同名子包，其能力必须与这里的声明一致。

`capabilities` 是「平台自身具备什么」，来自产品文档与站点观察，属于声明；
`verified_capabilities` 是「本机实测通过什么」，只能由真实调用成功来填。
两者必须分开：把声明当实现用，界面就会渲染出必然失败的按钮。

`login_modes` 已被 `/accounts/platforms` 与登录弹窗消费；额度与签到的
能力目前只有声明、没有实现，`verified_capabilities` 为空即表示两者均未验证。
"""
from dataclasses import dataclass
from enum import Enum

from fastapi import HTTPException


class LoginMode(str, Enum):
    """账号接入方式。

    - `oauth`：平台插件授权。后端创建授权、外壳打开登录页、后端轮询换 token。
      能同时拿到令牌与账号身份，WorkBuddy 走这条。
    - `external`：外壳开窗口登录后回传 Cookie，只有令牌不可用时才用，TRAE 仍走这条。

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
        # 站点与账号体系尚未确认，同 WorkBuddy 一样无已验证项
        verified_capabilities=frozenset(),
        login_url="https://www.trae.cn",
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
