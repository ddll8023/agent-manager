"""
操作日志的写入与查询。

写入只做 `db.add`，不提交事务：日志与触发它的操作同属一个事务，
操作回滚时日志一并回滚，避免出现「操作失败却留下成功日志」。
调用方在 commit 主操作时日志随之落库。

查询走分页，`account_name` 由左连接补充——日志里只存 id，
账号删除后仍要能看到当时的账号名，因此连接失败时保留 id 并留空名称。
"""
import uuid

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..models.account import Account
from ..models.operation_log import OperationLog

# 已实现的操作类型，供前端渲染筛选项。新增记录点时必须同步登记，
# 否则日志页会出现无法筛选的孤立取值。
OPERATIONS: dict[str, str] = {
    "account.create": "新增账号",
    "account.update": "修改账号",
    "account.delete": "删除账号",
    "login.start": "发起登录",
    "login.submit": "保存凭据",
    "login.fail": "登录失败",
    "login.cancel": "取消登录",
    "setting.update": "修改设置",
    "quota.refresh": "刷新额度",
    "checkin.claim": "签到",
}

MAX_PAGE_SIZE = 100


class OperationLogService:
    @staticmethod
    def record(
        db: Session,
        operation: str,
        status: str = "success",
        account_id: str | None = None,
        message: str | None = None,
    ) -> None:
        """追加一条日志到当前事务，不 commit。

        `message` 截断到 500 字：日志只用于排障，平台原始报文可能很长，
        整段入库会让列表查询变慢。
        """
        db.add(
            OperationLog(
                id=str(uuid.uuid4()),
                account_id=account_id,
                operation=operation,
                status=status,
                message=message[:500] if message else None,
            )
        )

    @staticmethod
    def query(
        db: Session,
        account_id: str | None = None,
        operation: str | None = None,
        status: str | None = None,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict], int]:
        """按条件分页查询，返回 (行字典列表, 总数)。

        返回字典而非 ORM 对象：`account_name` 来自连接查询，不属于模型字段，
        提前组装可以避免在 schema 层再查一次库。
        """
        page = max(1, page)
        page_size = min(MAX_PAGE_SIZE, max(1, page_size))

        query = db.query(OperationLog, Account.name).outerjoin(
            Account, Account.id == OperationLog.account_id
        )
        if account_id:
            query = query.filter(OperationLog.account_id == account_id)
        if operation:
            query = query.filter(OperationLog.operation == operation)
        if status:
            query = query.filter(OperationLog.status == status)
        if keyword:
            pattern = f"%{keyword}%"
            query = query.filter(
                or_(OperationLog.message.like(pattern), OperationLog.operation.like(pattern))
            )

        total = query.count()
        rows = (
            query.order_by(OperationLog.created_at.desc(), OperationLog.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )

        items = [
            {
                "id": log.id,
                "account_id": log.account_id,
                "account_name": account_name,
                "operation": log.operation,
                "operation_label": OPERATIONS.get(log.operation, log.operation),
                "status": log.status,
                "message": log.message,
                "created_at": log.created_at,
            }
            for log, account_name in rows
        ]
        return items, total

    @staticmethod
    def get(db: Session, log_id: str) -> dict | None:
        """取单条日志，供详情展示；不存在返回 None 由路由转 404。"""
        row = (
            db.query(OperationLog, Account.name)
            .outerjoin(Account, Account.id == OperationLog.account_id)
            .filter(OperationLog.id == log_id)
            .first()
        )
        if row is None:
            return None
        log, account_name = row
        return {
            "id": log.id,
            "account_id": log.account_id,
            "account_name": account_name,
            "operation": log.operation,
            "operation_label": OPERATIONS.get(log.operation, log.operation),
            "status": log.status,
            "message": log.message,
            "created_at": log.created_at,
        }
