"""
操作日志的写入与查询。

写入只做 `db.add`，不提交事务：日志与触发它的操作同属一个事务，
操作回滚时日志一并回滚，避免出现「操作失败却留下成功日志」。
调用方在 commit 主操作时日志随之落库。

查询走分页，`account_name` 由左连接补充——日志里只存 id，
账号删除后仍要能看到当时的账号名，因此连接失败时保留 id 并留空名称。
"""
import csv
import io
import uuid
from datetime import datetime, timezone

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
# 单次导出的行数上限：日志页是排障入口，不做全库导出
EXPORT_LIMIT = 5000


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
        start_at: datetime | None = None,
        end_at: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict], int]:
        """按条件分页查询，返回 (行字典列表, 总数)。

        返回字典而非 ORM 对象：`account_name` 来自连接查询，不属于模型字段，
        提前组装可以避免在 schema 层再查一次库。
        """
        page = max(1, page)
        page_size = min(MAX_PAGE_SIZE, max(1, page_size))

        query = _filtered_query(db, account_id, operation, status, keyword, start_at, end_at)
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
    def export(
        db: Session,
        account_id: str | None = None,
        operation: str | None = None,
        status: str | None = None,
        keyword: str | None = None,
        start_at: datetime | None = None,
        end_at: datetime | None = None,
    ) -> tuple[str, bool]:
        """按当前筛选条件导出 CSV，返回 (内容, 是否截断)。

        带 UTF-8 BOM 是为了让 Excel 直接识别中文；时间列标注 UTC，
        与库内 naive UTC 的存储口径一致。
        """
        query = _filtered_query(db, account_id, operation, status, keyword, start_at, end_at)
        rows = (
            query.order_by(OperationLog.created_at.desc(), OperationLog.id.desc())
            .limit(EXPORT_LIMIT + 1)
            .all()
        )
        truncated = len(rows) > EXPORT_LIMIT
        rows = rows[:EXPORT_LIMIT]

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["时间（UTC）", "操作", "操作类型", "状态", "账号", "说明"])
        for log, account_name in rows:
            writer.writerow(
                [
                    log.created_at.strftime("%Y-%m-%d %H:%M:%S") if log.created_at else "",
                    OPERATIONS.get(log.operation, log.operation),
                    log.operation,
                    _status_text(log.status),
                    account_name or log.account_id or "",
                    log.message or "",
                ]
            )
        return "\ufeff" + buffer.getvalue(), truncated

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


def _filtered_query(
    db: Session,
    account_id: str | None,
    operation: str | None,
    status: str | None,
    keyword: str | None,
    start_at: datetime | None,
    end_at: datetime | None,
):
    """列表与导出共用的筛选构造，避免两处条件漂移。"""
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
    if start_at:
        query = query.filter(OperationLog.created_at >= _as_utc_naive(start_at))
    if end_at:
        query = query.filter(OperationLog.created_at <= _as_utc_naive(end_at))
    return query


def _as_utc_naive(value: datetime) -> datetime:
    """把带时区的入参统一成 naive UTC，与库内时间列口径一致。"""
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _status_text(status: str) -> str:
    """CSV 里用可读状态，未知取值原样回显。"""
    return {"success": "成功", "failed": "失败"}.get(status, status)
