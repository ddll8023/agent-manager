"""
后端配置模块，负责加载环境变量与应用设置。

密钥不在配置里兜底生成，只声明来源：
`SECRET_KEY` 环境变量优先，为空时由 core/security.py 回落到 `SECRET_KEY_FILE`。
"""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./data/agent_manager.db"
    # 环境变量 SECRET_KEY 可覆盖密钥文件；留空表示使用密钥文件
    SECRET_KEY: str = ""
    # 密钥文件路径，首次使用时由 security 模块生成并写入
    SECRET_KEY_FILE: str = "./data/.secret_key"
    # 前端构建产物目录；非空且存在时由后端托管，Electron 主窗口直接加载同源地址
    FRONTEND_DIST: str = ""


settings = Settings()
