"""
系统设置 API：配置列表（含运行环境信息）与保存。

保存返回完整列表而不是回传入参，前端直接用返回值刷新界面，
不必再发一次列表请求。
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db.session import get_db
from ..schemas.settings import RuntimeInfo, SettingItem, SettingsOverview, SettingsSave
from ..services.settings import SettingsService
from .response import ApiResponse, success

router = APIRouter()


@router.post("/list", response_model=ApiResponse[SettingsOverview])
def list_settings(db: Session = Depends(get_db)):
    return success(
        SettingsOverview(
            settings=[SettingItem(**item) for item in SettingsService.list_all(db)],
            runtime=RuntimeInfo(**SettingsService.runtime_info(db)),
        )
    )


@router.post("/save", response_model=ApiResponse[list[SettingItem]])
def save_settings(payload: SettingsSave, db: Session = Depends(get_db)):
    items = SettingsService.save(db, payload.values)
    return success([SettingItem(**item) for item in items], "Settings saved")
