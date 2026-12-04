"""
操作日志数据模型。

记录账号、凭据、额度、签到四类操作的结果，供日志页与排障使用。

约束：
- 不写入任何凭据内容，`message` 只放平台返回的错误摘要或业务描述；
- 与主操作同事务写入，主操作回滚时日志一并回滚，不会出现「操作失败却有成功日志」。
"""
from datetime import datetime

from sqlalchemy import Column, DateTime, String, Text

from ..db.session import Base


class OperationLog(Base):
    __tablename__ = "operation_logs"

    id = Column(String, primary_key=True, index=True)
    # 可空：系统级操作（如设置变更）不归属具体账号
    account_id = Column(String, nullable=True, index=True)
    # account.create / account.update / account.delete / login.submit / ...
    operation = Column(String, nullable=False, index=True)
    # success / failed
    status = Column(String, nullable=False, default="success")
    message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
