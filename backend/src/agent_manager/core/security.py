"""
凭据加解密模块，负责账号凭据的对称加密与解密。

密钥来源固定为配置项 SECRET_KEY；该值必须是 Fernet 认可的 32 字节 url-safe
base64 字符串，开发环境可通过环境变量覆盖，不把可用密钥写进仓库。
"""
from cryptography.fernet import Fernet

from .config import settings


def _build_fernet() -> Fernet:
    """按配置构造 Fernet 实例；密钥格式不合规时直接失败，避免写入无法解密的密文。"""
    return Fernet(settings.SECRET_KEY.encode())


fernet = _build_fernet()


def encrypt_credential(data: str) -> str:
    """加密敏感数据。"""
    return fernet.encrypt(data.encode()).decode()


def decrypt_credential(encrypted_data: str) -> str:
    """解密敏感数据。"""
    return fernet.decrypt(encrypted_data.encode()).decode()
