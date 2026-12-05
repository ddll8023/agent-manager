"""
额度查询服务。

一次刷新写一批快照：同一 `fetched_at` 下的每行对应平台的一个额度分组。分组由
平台决定，不预设数量——WorkBuddy 返回套餐基础 / 赠送 / 购买 / 奖励四类，TRAE 只有
一个总积分窗口，Qoder CN 返回套餐额度 / 资源包 / 组织资源包三类。不就地更新历史
记录，额度变化只能靠时间序列还原。

平台能力以 `verified_capabilities` 为准：未验证的平台直接拒绝，不返回
「暂无数据」这类看起来正常、实际永远为空的结果。
"""
import uuid
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..adapters.base import BillingError, PlatformCapability, get_platform
from ..adapters.qoder import billing as qoder_billing
from ..adapters.trae import billing as trae_billing
from ..adapters.workbuddy import billing as workbuddy_billing
from ..models.account import Account
from ..models.quota_snapshot import QuotaSnapshot
from . import credentials as credential_store
from .accounts import AccountService
from .operation_logs import OperationLogService

# 最新快照扫描的行数上限：只用于还原最近状态，不做全量统计
MAX_SCAN_ROWS = 2000
# 单账号历史导出的行数上限，避免异常数据把响应体撑大
MAX_HISTORY_ROWS = 5000

# 平台 → 额度客户端。新增平台时在此登记一行，服务层不按平台名分支；
# 三个客户端函数签名一致（令牌、uid、域），差异留在各自适配器内部。
QUOTA_CLIENTS = {
    "WorkBuddy": workbuddy_billing,
    "TRAE": trae_billing,
    "Qoder CN": qoder_billing,
}


class QuotaService:
    @staticmethod
    def refresh(db: Session, account_id: str) -> list[QuotaSnapshot]:
        """向平台查询一次额度并落快照，返回本次写入的分组行。"""
        account = AccountService.get_account(db, account_id)
        spec = get_platform(account.platform)
        if PlatformCapability.QUOTA not in spec.verified_capabilities:
            raise HTTPException(
                status_code=400, detail=f"{spec.display_name} 的额度查询尚未验证，不能调用"
            )
        client = QUOTA_CLIENTS.get(account.platform)
        if client is None:
            raise HTTPException(status_code=400, detail=f"{spec.display_name} 的额度适配器未实现")

        payload = AccountService.credential_payload(db, account)
        if payload is None or (not payload.oauth and not payload.cookies):
            raise HTTPException(status_code=400, detail="账号没有可用凭据，请先登录")

        try:
            summary = client.fetch_quota(credential_store.platform_auth(payload))
        except BillingError as exc:
            # 失败也要留痕：额度为空时，日志是判断「没查」还是「查了失败」的唯一依据
            OperationLogService.record(
                db,
                "quota.refresh",
                status="failed",
                account_id=account.id,
                message=f"刷新额度失败：{exc.message}",
            )
            db.commit()
            status = 401 if exc.status == 401 else 502
            raise HTTPException(status_code=status, detail=exc.message) from exc

        fetched_at = datetime.utcnow()
        snapshots = [
            QuotaSnapshot(
                id=str(uuid.uuid4()),
                account_id=account.id,
                quota_type=group.kind,
                total=group.total,
                remaining=group.remaining,
                used=group.used,
                unit=group.unit,
                fetched_at=fetched_at,
            )
            for group in summary.groups
        ]
        if snapshots:
            db.add_all(snapshots)

        # 平台未返回分组时保持空列表，界面按「平台未返回额度」展示，不补 0
        detail = f"刷新额度「{account.name}」：{len(snapshots)} 个分组"
        if summary.subscription_name:
            detail += f"，套餐 {summary.subscription_name}"
        if not snapshots:
            detail += "（平台未返回额度分组）"
        OperationLogService.record(db, "quota.refresh", account_id=account.id, message=detail)
        db.commit()
        return snapshots

    @staticmethod
    def history(
        db: Session, account_id: str, days: int | None = None
    ) -> list[dict]:
        """按 `fetched_at` 升序返回账号快照批次，供报表趋势使用。

        `days` 为空表示全部时间；同一批刷新的多行归入同一个批次，
        批次内 `remaining_total` 只在单位一致时给出。
        """
        query = db.query(QuotaSnapshot).filter(QuotaSnapshot.account_id == account_id)
        if days:
            query = query.filter(
                QuotaSnapshot.fetched_at >= datetime.utcnow() - timedelta(days=days)
            )
        rows = (
            query.order_by(QuotaSnapshot.fetched_at.asc())
            .limit(MAX_HISTORY_ROWS)
            .all()
        )

        batches: dict[datetime, list[QuotaSnapshot]] = {}
        order: list[datetime] = []
        for row in rows:
            if row.fetched_at not in batches:
                batches[row.fetched_at] = []
                order.append(row.fetched_at)
            batches[row.fetched_at].append(row)

        return [
            {
                "fetched_at": stamp,
                "remaining_total": _sum_remaining(batches[stamp]),
                "snapshots": batches[stamp],
            }
            for stamp in order
        ]

    @staticmethod
    def latest(db: Session, account_id: str | None = None) -> list[dict]:
        """取每个账号最新一批快照，供接口按账号聚合输出。

        按 `fetched_at` 倒序扫描后按账号分组：同一时间戳的行属于同一次刷新，
        只保留每个账号的第一批，避免把历史批次混进当前展示。
        """
        query = db.query(QuotaSnapshot)
        if account_id:
            query = query.filter(QuotaSnapshot.account_id == account_id)
        rows = query.order_by(QuotaSnapshot.fetched_at.desc()).limit(MAX_SCAN_ROWS).all()

        batches: dict[str, list[QuotaSnapshot]] = {}
        stamps: dict[str, datetime] = {}
        for row in rows:
            stamp = stamps.get(row.account_id)
            if stamp is None:
                stamps[row.account_id] = row.fetched_at
                batches[row.account_id] = [row]
            elif row.fetched_at == stamp:
                batches[row.account_id].append(row)

        return [
            {
                "account_id": aid,
                "fetched_at": stamps[aid],
                "remaining_total": _sum_remaining(batches[aid]),
                "snapshots": batches[aid],
            }
            for aid in batches
        ]


def _sum_remaining(rows: list[QuotaSnapshot]) -> float | None:
    """仅在同一单位下求和；单位不一致或全为空时返回 None。"""
    units = {row.unit for row in rows}
    if len(units) != 1:
        return None
    values = [row.remaining for row in rows if row.remaining is not None]
    if not values:
        return None
    return round(sum(values), 2)
