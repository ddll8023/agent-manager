"""
额度与用量报表聚合。

报表只读本地账号与额度快照，不触发平台请求：

- 平台概览与账号明细取各账号最新一批快照；
- 本期消耗按所选周期内最早与最新快照的 `used` 差值估算，快照不足两次时留空；
  最新值小于最早值时按「周期内重置」处理，取最新 `used`；
- 签到摘要取 `checkin_records`，作为报表的次要块。

删除账号后快照仍保留 `account_id`，但无法再关联平台，统一归入「未知平台」。
"""
from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models.account import Account
from ..models.checkin_record import CheckinRecord
from ..models.quota_snapshot import QuotaSnapshot
from ..schemas.reports import (
    AccountQuotaReport,
    CheckinSummary,
    PlatformOverview,
    QuotaGroupReport,
    QuotaReportSummary,
)
from .quotas import QuotaService


class ReportService:
    @staticmethod
    def quota_report(db: Session, days: int | None) -> QuotaReportSummary:
        """按周期生成额度与用量报表；`days=None` 表示全部时间。"""
        since = datetime.utcnow() - timedelta(days=days) if days else None
        accounts = db.query(Account).order_by(Account.created_at).all()
        latest = {item["account_id"]: item for item in QuotaService.latest(db)}
        history = _history_by_account(db, since)

        return QuotaReportSummary(
            generated_at=datetime.utcnow(),
            days=days,
            platforms=_platform_overview(accounts, latest),
            accounts=[
                _account_report(account, latest.get(account.id), history.get(account.id, {}))
                for account in accounts
            ],
            checkins=_checkin_summary(db, since),
        )


def _history_by_account(
    db: Session, since: datetime | None
) -> dict[str, dict[str, list[QuotaSnapshot]]]:
    """按账号与额度分组收集周期内快照，时间升序。"""
    query = db.query(QuotaSnapshot).order_by(
        QuotaSnapshot.account_id,
        QuotaSnapshot.quota_type,
        QuotaSnapshot.fetched_at,
    )
    if since:
        query = query.filter(QuotaSnapshot.fetched_at >= since)

    grouped: dict[str, dict[str, list[QuotaSnapshot]]] = {}
    for row in query.all():
        by_type = grouped.setdefault(row.account_id, {})
        by_type.setdefault(row.quota_type or "", []).append(row)
    return grouped


def _account_report(
    account: Account,
    latest: dict | None,
    history: dict[str, list[QuotaSnapshot]],
) -> AccountQuotaReport:
    """组装单账号明细；未刷新过的账号只保留基础信息。"""
    latest_by_type = {}
    if latest:
        latest_by_type = {row.quota_type or "": row for row in latest["snapshots"]}

    # 最新批次的顺序即展示顺序；历史里出现但最新批次没有的类型补在后面
    ordered_types = list(latest_by_type.keys())
    for quota_type in history.keys():
        if quota_type not in latest_by_type:
            ordered_types.append(quota_type)

    groups = []
    for quota_type in ordered_types:
        snapshot = latest_by_type.get(quota_type)
        groups.append(
            QuotaGroupReport(
                quota_type=(snapshot.quota_type if snapshot else quota_type or None),
                total=snapshot.total if snapshot else None,
                remaining=snapshot.remaining if snapshot else None,
                used=snapshot.used if snapshot else None,
                unit=snapshot.unit if snapshot else None,
                period_used=_period_used(history.get(quota_type, [])),
            )
        )

    units = [group.unit for group in groups]
    return AccountQuotaReport(
        account_id=account.id,
        account_name=account.name,
        platform=account.platform,
        enabled=account.enabled,
        status=account.status,
        refreshed_at=latest.get("fetched_at") if latest else None,
        remaining_total=latest.get("remaining_total") if latest else None,
        used_total=_sum_known([group.used for group in groups], units),
        period_used=_sum_known([group.period_used for group in groups], units),
        groups=groups,
    )


def _period_used(rows: list[QuotaSnapshot]) -> float | None:
    """周期内已用差值；快照不足两次或 used 缺失时返回 None。"""
    values = [(row.fetched_at, row.used) for row in rows if row.used is not None]
    if len(values) < 2:
        return None
    first = values[0][1]
    last = values[-1][1]
    # 最新小于最早说明周期内发生过重置，取当前周期的已用量
    return round(last - first, 2) if last >= first else round(last, 2)


def _sum_known(values: list[float | None], units: list[str | None]) -> float | None:
    """仅在同单位且全部有值时求和；任一未知返回 None，不把未知当 0。"""
    if not values or any(value is None for value in values):
        return None
    if len({unit for unit in units}) != 1:
        return None
    return round(sum(value for value in values if value is not None), 2)


def _platform_overview(accounts: list[Account], latest: dict[str, dict]) -> list[PlatformOverview]:
    """按平台汇总账号数与已刷新账号的最新剩余。"""
    grouped: dict[str, dict] = {}
    for account in accounts:
        entry = grouped.setdefault(
            account.platform,
            {
                "accounts": 0,
                "refreshed": 0,
                "remaining": 0.0,
                "unknown": False,
                "units": set(),
                "refreshed_at": None,
            },
        )
        entry["accounts"] += 1

        item = latest.get(account.id)
        if item is None:
            continue
        entry["refreshed"] += 1
        for snapshot in item["snapshots"]:
            if snapshot.unit:
                entry["units"].add(snapshot.unit)
        remaining = item.get("remaining_total")
        if remaining is None:
            entry["unknown"] = True
        else:
            entry["remaining"] += float(remaining)
        fetched_at = item.get("fetched_at")
        if fetched_at and (entry["refreshed_at"] is None or fetched_at > entry["refreshed_at"]):
            entry["refreshed_at"] = fetched_at

    return [
        PlatformOverview(
            platform=platform,
            accounts=entry["accounts"],
            refreshed_accounts=entry["refreshed"],
            remaining_total=(
                None
                if entry["refreshed"] == 0 or entry["unknown"]
                else round(entry["remaining"], 2)
            ),
            unit=next(iter(entry["units"])) if len(entry["units"]) == 1 else None,
            refreshed_at=entry["refreshed_at"],
        )
        for platform, entry in sorted(grouped.items())
    ]


def _checkin_summary(db: Session, since: datetime | None) -> CheckinSummary:
    """签到尝试按状态计数，奖励汇总取 `reward_value`。"""
    query = db.query(
        CheckinRecord.status,
        func.count(CheckinRecord.id),
        func.sum(CheckinRecord.reward_value),
    )
    if since:
        query = query.filter(CheckinRecord.attempted_at >= since)
    rows = query.group_by(CheckinRecord.status).all()

    counts: dict[str, int] = {}
    reward_total = 0.0
    has_reward = False
    for status, count, reward in rows:
        counts[status] = int(count)
        if reward is not None:
            reward_total += float(reward)
            has_reward = True

    total = sum(counts.values())
    success = counts.get("success", 0)
    already = counts.get("already_checked", 0)
    return CheckinSummary(
        total=total,
        success=success,
        already=already,
        failed=max(0, total - success - already),
        reward_total=round(reward_total, 2) if has_reward else None,
    )
