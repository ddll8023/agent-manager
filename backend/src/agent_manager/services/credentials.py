"""
凭据编解码：账号凭据进出的唯一加解密入口。

`credentials.encrypted_data` 里存的是 `CredentialPayload` 的 JSON 密文。
升级前写入的是裸字符串，`decode()` 会把它当作 manual 凭据读回，因此
历史数据不需要迁移即可继续使用。

读取路径默认只产出 `CredentialSummary`。唯一例外是 `platform_auth()`：它把令牌与
Cookie 交给适配器，仅限服务层内部调用，接口层不得使用。
"""
from pydantic import ValidationError

from ..adapters.base import PlatformAuth
from ..core.security import decrypt_credential, encrypt_credential
from ..schemas.credential import CredentialKind, CredentialPayload, CredentialSummary


def encode(payload: CredentialPayload) -> str:
    """序列化并加密；不校验内容，空凭据由调用方决定是否写入。"""
    return encrypt_credential(payload.model_dump_json())


def decode(encrypted: str) -> CredentialPayload:
    """解密并解析。非 JSON 的历史数据回退为 manual，避免升级后旧凭据不可读。"""
    plaintext = decrypt_credential(encrypted)
    try:
        return CredentialPayload.model_validate_json(plaintext)
    except ValidationError:
        # 升级前存的是裸字符串，JSON 解析与字段校验都会以 ValidationError 结束
        return CredentialPayload(kind=CredentialKind.MANUAL, secret=plaintext)


def summarize(encrypted: str) -> CredentialSummary:
    """只取元信息。密文损坏或密钥不匹配时抛异常，由调用方决定降级方式。"""
    payload = decode(encrypted)
    return CredentialSummary(
        kind=payload.kind,
        captured_at=payload.captured_at,
        expires_at=payload.expires_at,
        has_secret=bool(payload.secret or payload.cookies or payload.oauth),
    )


def platform_auth(payload: CredentialPayload) -> PlatformAuth:
    """把凭据转成平台调用载体。

    各平台用到的字段不同（WorkBuddy 用令牌与域，TRAE 优先用 Cookie），这里
    原样搬运，不判断哪个更有效——可用性由适配器决定。两者都为空时返回空载体，
    由调用方拒绝并提示重新登录。
    """
    oauth = payload.oauth
    return PlatformAuth(
        access_token=(oauth.access_token if oauth else "") or "",
        cookies=dict(payload.cookies or {}),
        uid=payload.platform_uid or "",
        domain=oauth.domain if oauth else None,
    )
