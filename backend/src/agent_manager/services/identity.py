"""
账号身份的归一化。

登录窗口会回传页面里读到的身份候选（邮箱 / 用户名 / uid），本模块负责把
「候选」变成「可写库的账号标识」：只有通过校验的值才会落到
`accounts.account_identifier`，取不到就返回空串，让界面降级为「待登录确认」。

校验存在的意义是防止把页面上的杂项文本当身份：DOM 里出现的邮箱往往是
客服邮箱或页脚，长度、字符集都要卡住，宁可不填也不写错。
"""
import re
from dataclasses import dataclass

from ..schemas.logins import IdentityHints

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")

# 站点页脚里常见的联系方式，不视为账号身份
BLOCKED_EMAIL_DOMAINS = ("example.com", "example.org", "localhost")
# 系统信箱不是用户账号：页面上出现频率高，且都不属于具体人
BLOCKED_EMAIL_LOCALPARTS = (
    "noreply", "no-reply", "donotreply", "do-not-reply",
    "support", "service", "contact", "privacy", "legal",
)

MAX_EMAIL_LENGTH = 100
MAX_NAME_LENGTH = 64


@dataclass(frozen=True)
class ResolvedIdentity:
    """归一化结果。`kind` 表示命中来源，用于日志与界面提示。"""

    value: str = ""
    kind: str = ""

    def __bool__(self) -> bool:
        return bool(self.value)


def resolve(hints: IdentityHints | None) -> ResolvedIdentity:
    """按 邮箱 → 用户名 → uid 的顺序取第一个通过校验的值。

    邮箱优先是产品要求：用户看列表时最容易确认的是邮箱。
    """
    if hints is None:
        return ResolvedIdentity()

    email = (hints.email or "").strip()
    if _is_email(email):
        return ResolvedIdentity(email, "email")

    username = (hints.username or "").strip()
    if _is_name(username):
        return ResolvedIdentity(username, "username")

    uid = (hints.uid or "").strip()
    if _is_name(uid):
        return ResolvedIdentity(uid, "uid")

    return ResolvedIdentity()


def _is_email(value: str) -> bool:
    if not value or len(value) > MAX_EMAIL_LENGTH or not EMAIL_RE.match(value):
        return False
    local, _, domain = value.rpartition("@")
    domain = domain.lower()
    if domain in BLOCKED_EMAIL_DOMAINS or any(domain.endswith(f".{blocked}") for blocked in BLOCKED_EMAIL_DOMAINS):
        return False
    return local.split("+", 1)[0].lower() not in BLOCKED_EMAIL_LOCALPARTS


def _is_name(value: str) -> bool:
    """用户名与 uid 共用一套宽松校验。

    只排除会污染展示的字符：`@`（多半是截断的邮箱）、`/` 与 `:`（URL 或时间片段）、
    控制字符。中文用户名允许通过。
    """
    if not value or len(value) > MAX_NAME_LENGTH:
        return False
    if any(char in value for char in "@/:\n\r\t"):
        return False
    return any(char.isalnum() for char in value)
