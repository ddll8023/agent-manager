"""
系统配置 Schema。

出参由 `SettingsService` 组装，字段与 `SETTINGS` 声明一一对应；
`minimum` / `maximum` 只在整数类型上有值，前端用它做输入范围提示。
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class SettingItem(BaseModel):
    key: str
    label: str
    # 值类型，目前只有 int；前端按此决定控件
    kind: str
    value: str
    default: str
    description: str
    minimum: Optional[int] = None
    maximum: Optional[int] = None
    updated_at: Optional[datetime] = None


class SettingsSave(BaseModel):
    """按 key 提交，允许只传部分项；未登记键由服务层拒绝。"""

    values: dict[str, str] = Field(default_factory=dict)


class RuntimeInfo(BaseModel):
    """本地运行环境落点，不含凭据内容。"""

    database_path: str
    database_size: int
    # env 表示由环境变量 SECRET_KEY 提供，file 表示使用密钥文件
    secret_key_source: str
    secret_key_file: str
    secret_key_exists: bool
    log_count: int


class SettingsOverview(BaseModel):
    settings: list[SettingItem]
    runtime: RuntimeInfo
