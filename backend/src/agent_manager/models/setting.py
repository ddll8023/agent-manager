"""
系统配置数据模型。

键值结构，值统一存字符串，由 `services/settings.py` 按声明的类型读写。
只登记真正有消费者的配置项；没有读取方的配置不写入，避免界面上出现
改了也不生效的假开关。
"""
from datetime import datetime

from sqlalchemy import Column, DateTime, String, Text

from ..db.session import Base


class Setting(Base):
    __tablename__ = "settings"

    key = Column(String, primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
