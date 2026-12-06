"""
签到服务：查询活动状态、执行签到、记录历史。

状态查询不落库：签到状态是「此刻」的事实，落库只会得到过期结论；需要历史时
看 `checkin_records`。每次签到尝试——成功、已签到、不符合条件、失败——都写一条
记录，否则「今天到底签没签」只能靠猜。

平台能力不用于拦截：状态查询与领取都只看「有没有适配器」。未实测的领取能力由
`CheckinStatusRead.claim_verified` 下发，界面据此标注「未实测」——若要求先验证再
允许调用，领取入口会因拿不到验证结果而永久不可用。没有适配器的平台在服务层直接
拒绝，并在状态里给出原因，而不是返回「未签到」这种会误导的默认值。
"""
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..adapters.base import BillingError, PlatformCapability, get_platform
from ..adapters.qoder import billing as qoder_billing
from ..adapters.trae import billing as trae_billing
from ..adapters.workbuddy import billing as workbuddy_billing
from ..models.account import Account
from ..models.checkin_record import CheckinRecord
from ..schemas.checkins import CheckinRecordPage, CheckinResultRead, CheckinStatusRead
from ..schemas.credential import CredentialPayload
from . import credentials as credential_store
from .accounts import AccountService
from .operation_logs import OperationLogService

MAX_PAGE_SIZE = 100

# 平台 → 签到客户端，签名与额度客户端一致
CHECKIN_CLIENTS = {
    "WorkBuddy": workbuddy_billing,
    "TRAE": trae_billing,
    "Qoder CN": qoder_billing,
}

# 平台结果语义 → 落库状态。already 不算失败，但也不是本次领取
_OUTCOME_STATUS = {
    "success": "success",
    "already": "already_checked",
    "ineligible": "failed",
    "inactive": "failed",
}


class CheckinService:
    @staticmethod
    def status(db: Session, account_id: str) -> CheckinStatusRead:
        """查单个账号的签到状态。"""
        account = AccountService.get_account(db, account_id)
        return CheckinService._status_of(db, account)

    @staticmethod
    def overview(db: Session) -> list[CheckinStatusRead]:
        """按账号返回状态。单个账号失败只写进该条的 `error`，不影响其余账号。

        平台查询彼此独立，串行执行会让首页等待各平台耗时之和。这里先在主线程
        取出每个账号的凭据，再用线程池并发请求；worker 不访问 Session——
        SQLAlchemy Session 与 SQLite 连接都不能跨线程共用。
        """
        accounts = db.query(Account).order_by(Account.created_at).all()
        jobs = [
            (account, AccountService.credential_payload(db, account)) for account in accounts
        ]
        if not jobs:
            return []
        with ThreadPoolExecutor(max_workers=min(len(jobs), 4)) as pool:
            return list(
                pool.map(
                    lambda job: CheckinService._status_from_credential(job[0], job[1]),
                    jobs,
                )
            )

    @staticmethod
    def _status_of(db: Session, account: Account) -> CheckinStatusRead:
        """查询单账号状态；凭据在主线程取出后再发平台请求。"""
        return CheckinService._status_from_credential(
            account, AccountService.credential_payload(db, account)
        )

    @staticmethod
    def _status_from_credential(
        account: Account, credential: CredentialPayload | None
    ) -> CheckinStatusRead:
        """由账号与凭据构造签到状态；不访问数据库，供线程池并发调用。

        「状态查询已验证」与「领取已实测」是两件事：状态接口本机实测通过，
        所以未实测领取时仍然渲染状态，只把 `claim_verified` 置假由界面标注。
        没有适配器的平台直接给原因，不返回「未签到」这种会误导的默认值。
        """
        spec = get_platform(account.platform)
        claim_verified = PlatformCapability.CHECKIN in spec.verified_capabilities
        base = CheckinStatusRead(account_id=account.id, claim_verified=claim_verified)
        if not account.enabled:
            base.error = "账号已停用"
            return base
        client = CHECKIN_CLIENTS.get(account.platform)
        if client is None or PlatformCapability.CHECKIN not in spec.capabilities:
            base.error = f"{spec.display_name} 的签到适配器未实现"
            return base

        if credential is None or (not credential.oauth and not credential.cookies):
            base.error = "账号没有可用凭据，请先登录"
            return base

        try:
            status = client.fetch_checkin_status(credential_store.platform_auth(credential))
        except BillingError as exc:
            base.error = exc.message
            return base

        return CheckinStatusRead(
            account_id=account.id,
            claim_verified=claim_verified,
            active=status.active,
            checked_in=status.checked_in,
            streak_days=status.streak_days,
            daily_credit=status.daily_credit,
            today_credit=status.today_credit,
            total_credits=status.total_credits,
            activity_name=status.activity_name,
            claim_button_text=status.claim_button_text,
            start_time=status.start_time,
            end_time=status.end_time,
            week_progress=status.week_progress,
        )

    @staticmethod
    def claim(db: Session, account_id: str, source: str = "manual") -> CheckinResultRead:
        """执行签到并落一条尝试记录，成功与各类拒绝都保留。

        不校验 `verified_capabilities`：领取是本机唯一能产出验证结果的动作，
        若要求先验证再允许调用，入口就被自己锁死了。平台适配器与令牌仍是硬条件。
        """
        account = AccountService.get_account(db, account_id)
        spec = get_platform(account.platform)
        client = CHECKIN_CLIENTS.get(account.platform)
        if client is None or PlatformCapability.CHECKIN not in spec.capabilities:
            raise HTTPException(status_code=400, detail=f"{spec.display_name} 的签到适配器未实现")
        if not account.enabled:
            raise HTTPException(status_code=400, detail="账号已停用")

        credential = AccountService.credential_payload(db, account)
        if credential is None or (not credential.oauth and not credential.cookies):
            raise HTTPException(status_code=400, detail="账号没有可用凭据，请先登录")

        try:
            result = client.claim_checkin(credential_store.platform_auth(credential))
        except BillingError as exc:
            CheckinService._save_attempt(db, account, "failed", None, source, exc.message)
            db.commit()
            status = 401 if exc.status == 401 else 502
            raise HTTPException(status_code=status, detail=exc.message) from exc

        record = CheckinService._save_attempt(
            db,
            account,
            _OUTCOME_STATUS.get(result.outcome, "failed"),
            result.credit,
            source,
            result.message,
            streak_days=result.streak_days,
        )
        db.commit()
        db.refresh(record)
        return CheckinResultRead(
            account_id=account.id,
            outcome=result.outcome,
            credit=result.credit,
            streak_days=result.streak_days,
            message=result.message,
            record=record,
        )

    @staticmethod
    def _save_attempt(
        db: Session,
        account: Account,
        status: str,
        credit: float | None,
        source: str,
        message: str,
        streak_days: int | None = None,
    ) -> CheckinRecord:
        """写一条尝试记录并登记操作日志；日志与记录同事务提交。"""
        record = CheckinRecord(
            id=str(uuid.uuid4()),
            account_id=account.id,
            status=status,
            reward_value=credit,
            # 平台只返回数值不声明单位，按「未返回」留空
            reward_unit=None,
            source=source,
            message=message,
            attempted_at=datetime.utcnow(),
        )
        db.add(record)

        detail = f"签到「{account.name}」：{message}"
        if credit is not None:
            detail += f"，获得 {credit:g}"
        if streak_days is not None:
            detail += f"，连续 {streak_days} 天"
        OperationLogService.record(
            db,
            "checkin.claim",
            status="success" if status in ("success", "already_checked") else "failed",
            account_id=account.id,
            message=detail,
        )
        return record

    @staticmethod
    def records(db: Session, account_id: str | None, page: int, page_size: int) -> CheckinRecordPage:
        """历史记录分页，最新在前。"""
        page = max(1, page)
        page_size = min(MAX_PAGE_SIZE, max(1, page_size))
        query = db.query(CheckinRecord)
        if account_id:
            query = query.filter(CheckinRecord.account_id == account_id)
        total = query.count()
        rows = (
            query.order_by(CheckinRecord.attempted_at.desc(), CheckinRecord.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return CheckinRecordPage(items=rows, total=total, page=page, page_size=page_size)
