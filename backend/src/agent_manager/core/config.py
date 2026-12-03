"""
后端配置模块，负责加载环境变量与应用设置。
"""
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./data/agent_manager.db"
    # 供 core/security.py 派生 Fernet 密钥；开发环境通过环境变量覆盖
    SECRET_KEY: str = ""

settings = Settings()
