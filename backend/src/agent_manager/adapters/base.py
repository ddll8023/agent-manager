"""
平台定义：登录方式与平台能力的唯一声明处。

平台差异（支持哪些登录方式、能否查额度或签到）集中在这里，账号服务与
界面按声明取用，不按平台名散落分支。新增平台时先登记，再让调用方按声明
分支；平台专属逻辑追加同名子包，其能力必须与这里的声明一致。

`login_modes` 已被 `/accounts/platforms` 与登录弹窗消费；`capabilities`
尚未被调度使用，额度与签到接入后才会读取。
"""
from dataclasses import dataclass
from enum import Enum

from fastapi import HTTPException


class LoginMode(str, Enum):
    """账号接入方式。

    manual 手工粘贴凭据；cookie 导入浏览器会话；external 由 Electron 外壳开窗口
    登录后回传 Cookie。后端不驱动浏览器，三种方式都由外部提供结果。
    """
    MANUAL = "manual"
    COOKIE = "cookie"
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
    login_url: str | None = None


PLATFORMS: dict[str, PlatformSpec] = {
    "WorkBuddy": PlatformSpec(
        key="WorkBuddy",
        display_name="WorkBuddy",
        login_modes=(LoginMode.EXTERNAL, LoginMode.MANUAL),
        capabilities=frozenset({
            PlatformCapability.LOGIN,
            PlatformCapability.QUOTA,
            PlatformCapability.CHECKIN,
        }),
        login_url="https://www.workbuddy.cn",
    ),
    "TRAE": PlatformSpec(
        key="TRAE",
        display_name="TRAE Agent",
        # Trae 网页端用 sessionid 会话，手机号/邮箱登录后由浏览器持有，统一走登录窗口
        login_modes=(LoginMode.EXTERNAL, LoginMode.COOKIE, LoginMode.MANUAL),
        capabilities=frozenset({
            PlatformCapability.LOGIN,
            PlatformCapability.QUOTA,
            PlatformCapability.CHECKIN,
        }),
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
