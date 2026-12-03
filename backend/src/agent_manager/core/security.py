"""
凭据加解密模块，负责账号凭据的对称加密与解密。

密钥来源优先级：
1. 环境变量 `SECRET_KEY`（须为 Fernet 认可的 32 字节 url-safe base64 字符串）；
2. 密钥文件 `settings.SECRET_KEY_FILE`，不存在时自动生成并写入（权限 0600）。

密钥随 `data/` 目录一起备份，换机恢复后仍可解密；`data/` 已被 .gitignore 忽略。
"""
import os
from pathlib import Path

from cryptography.fernet import Fernet

from .config import settings

_fernet: Fernet | None = None


def _read_or_create_key_file() -> str:
    """读取密钥文件，不存在时生成并写入；权限收紧到仅当前用户可读写。"""
    path = Path(settings.SECRET_KEY_FILE)
    if path.exists():
        return path.read_text(encoding="utf-8").strip()

    path.parent.mkdir(parents=True, exist_ok=True)
    key = Fernet.generate_key().decode()
    path.write_text(key, encoding="utf-8")
    os.chmod(path, 0o600)
    return key


def _load_key() -> str:
    """按优先级返回密钥字符串，格式不合规时直接失败，避免写入无法解密的密文。"""
    key = settings.SECRET_KEY.strip() or _read_or_create_key_file()
    try:
        Fernet(key.encode())
    except (ValueError, TypeError) as exc:
        raise RuntimeError(
            "凭据加密密钥不可用：请提供 Fernet 格式密钥，或删除 SECRET_KEY_FILE 让程序重新生成"
        ) from exc
    return key


def get_fernet() -> Fernet:
    """惰性构造 Fernet 实例，密钥只在首次使用时解析。"""
    global _fernet
    if _fernet is None:
        _fernet = Fernet(_load_key().encode())
    return _fernet


def encrypt_credential(data: str) -> str:
    """加密敏感数据。"""
    return get_fernet().encrypt(data.encode()).decode()


def decrypt_credential(encrypted_data: str) -> str:
    """解密敏感数据。"""
    return get_fernet().decrypt(encrypted_data.encode()).decode()
