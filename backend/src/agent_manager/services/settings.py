"""
系统配置的读取、校验与落库。

只登记真正有消费者的配置项：`SETTINGS` 里没有声明过的键一律拒绝写入，
界面上因此不会出现「改了也不生效」的开关。新增配置的流程是
「先有读取方，再登记声明，最后暴露到界面」。

值统一以字符串存库，读写按声明类型转换；库里的值非法（如被手工改坏）时
回落默认值而不是抛错——设置坏了不应让整个应用无法启动。
"""
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..core.config import settings as app_settings
from ..models.operation_log import OperationLog
from ..models.setting import Setting
from .operation_logs import OperationLogService


@dataclass(frozen=True)
class SettingDef:
    """一项配置的静态声明。frozen 与平台声明一致，防止运行期改写。"""

    key: str
    label: str
    kind: str
    default: str
    description: str
    minimum: int | None = None
    maximum: int | None = None


SETTINGS: dict[str, SettingDef] = {
    "login_session_ttl_minutes": SettingDef(
        key="login_session_ttl_minutes",
        label="登录会话有效期",
        kind="int",
        default="10",
        description="发起登录后等待完成的时间，超时会话自动失效，单位分钟。",
        minimum=1,
        maximum=1440,
    ),
}


class SettingsService:
    @staticmethod
    def _stored(db: Session) -> dict[str, Setting]:
        return {row.key: row for row in db.query(Setting).all()}

    @staticmethod
    def get_int(db: Session, key: str) -> int:
        """按声明读取整数配置；缺记录或值非法时返回默认值。"""
        definition = SETTINGS[key]
        row = db.get(Setting, key)
        if row is None:
            return int(definition.default)
        try:
            value = int(row.value)
        except (TypeError, ValueError):
            return int(definition.default)
        if definition.minimum is not None and value < definition.minimum:
            return int(definition.default)
        if definition.maximum is not None and value > definition.maximum:
            return int(definition.default)
        return value

    @staticmethod
    def list_all(db: Session) -> list[dict]:
        """按声明顺序返回全部配置项，带上当前值、默认值与更新时间。"""
        stored = SettingsService._stored(db)
        items = []
        for definition in SETTINGS.values():
            row = stored.get(definition.key)
            items.append({
                "key": definition.key,
                "label": definition.label,
                "kind": definition.kind,
                "value": row.value if row else definition.default,
                "default": definition.default,
                "description": definition.description,
                "minimum": definition.minimum,
                "maximum": definition.maximum,
                "updated_at": row.updated_at if row else None,
            })
        return items

    @staticmethod
    def save(db: Session, values: dict[str, str]) -> list[dict]:
        """校验并写入配置，返回保存后的完整列表。

        未登记的键直接 400：静默忽略会让调用方以为保存成功。
        """
        if not values:
            raise HTTPException(status_code=400, detail="No setting provided")

        normalized: dict[str, str] = {}
        for key, raw in values.items():
            definition = SETTINGS.get(key)
            if definition is None:
                raise HTTPException(status_code=400, detail=f"Unknown setting: {key}")
            normalized[key] = SettingsService._normalize(definition, raw)

        stored = SettingsService._stored(db)
        changed: list[str] = []
        for key, value in normalized.items():
            row = stored.get(key)
            if row is None:
                db.add(Setting(key=key, value=value))
                changed.append(key)
            elif row.value != value:
                row.value = value
                changed.append(key)

        if changed:
            labels = "、".join(SETTINGS[key].label for key in changed)
            OperationLogService.record(db, "setting.update", message=f"修改设置：{labels}")
        db.commit()
        return SettingsService.list_all(db)

    @staticmethod
    def _normalize(definition: SettingDef, raw: str) -> str:
        """按声明类型校验单个值，非法时 400 并给出可用范围。"""
        text = str(raw).strip()
        if definition.kind == "int":
            try:
                value = int(text)
            except ValueError as exc:
                raise HTTPException(
                    status_code=400, detail=f"{definition.label} 必须是整数"
                ) from exc
            if definition.minimum is not None and value < definition.minimum:
                raise HTTPException(
                    status_code=400,
                    detail=f"{definition.label} 不能小于 {definition.minimum}",
                )
            if definition.maximum is not None and value > definition.maximum:
                raise HTTPException(
                    status_code=400,
                    detail=f"{definition.label} 不能大于 {definition.maximum}",
                )
            return str(value)
        return text

    @staticmethod
    def runtime_info(db: Session) -> dict:
        """运行环境信息，供设置页展示本地数据落点；不含任何凭据内容。"""
        database_path = app_settings.DATABASE_URL.removeprefix("sqlite:///")
        database_file = Path(database_path).resolve() if database_path else None
        secret_key_file = Path(app_settings.SECRET_KEY_FILE).resolve()

        return {
            "database_path": str(database_file) if database_file else "",
            "database_size": database_file.stat().st_size if database_file and database_file.exists() else 0,
            "secret_key_source": "env" if app_settings.SECRET_KEY.strip() else "file",
            "secret_key_file": str(secret_key_file),
            "secret_key_exists": secret_key_file.exists(),
            "log_count": db.query(OperationLog).count(),
        }
