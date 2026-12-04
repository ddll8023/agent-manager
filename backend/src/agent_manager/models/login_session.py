"""
登录会话数据模型。

一次登录尝试一条记录：从发起、等待用户在登录窗口完成或提交凭据，到成功或失败。
会话只保存过程状态，**不保存任何凭据内容**——凭据写入
`credentials` 表，与会话生命周期解耦。
"""
from datetime import datetime

from sqlalchemy import Column, DateTime, String

from ..db.session import Base


class LoginSession(Base):
    __tablename__ = "login_sessions"

    id = Column(String, primary_key=True, index=True)
    platform = Column(String, nullable=False, index=True)
    account_id = Column(String, nullable=True, index=True)
    # 当前只会写 external；历史记录可能有 manual / cookie，读取侧按字符串处理
    mode = Column(String, nullable=False)
    # pending / awaiting_user / verifying / success / failed / expired
    status = Column(String, nullable=False, default="pending")
    # expired / risk_blocked / credential_invalid / network，仅失败时有值
    failure_reason = Column(String, nullable=True)
    message = Column(String, nullable=True)
    # 插件授权的 state，换 token 时回传；仅 oauth 会话有值
    oauth_state = Column(String, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
