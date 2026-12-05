"""
应用入口，负责创建 FastAPI 实例、注册中间件、异常处理器与路由，并在启动时完成建表。

建表只使用当前 Model 定义生成完整 Schema，不引入数据库迁移链。
"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api.accounts import router as accounts_router
from .api.checkins import router as checkins_router
from .api.logins import router as logins_router
from .api.logs import router as logs_router
from .api.quotas import router as quotas_router
from .api.reports import router as reports_router
from .api.response import register_exception_handlers
from .api.settings import router as settings_router
from .core.config import settings
from .db.session import Base, engine
from .models.account import Account  # noqa: F401  导入以注册到 Base.metadata
from .models.checkin_record import CheckinRecord  # noqa: F401  导入以注册到 Base.metadata
from .models.credential import Credential  # noqa: F401  导入以注册到 Base.metadata
from .models.login_session import LoginSession  # noqa: F401  导入以注册到 Base.metadata
from .models.operation_log import OperationLog  # noqa: F401  导入以注册到 Base.metadata
from .models.quota_snapshot import QuotaSnapshot  # noqa: F401  导入以注册到 Base.metadata
from .models.setting import Setting  # noqa: F401  导入以注册到 Base.metadata

app = FastAPI()

register_exception_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(accounts_router, prefix="/api/v1/accounts", tags=["accounts"])
app.include_router(checkins_router, prefix="/api/v1/checkins", tags=["checkins"])
app.include_router(logins_router, prefix="/api/v1/logins", tags=["logins"])
app.include_router(logs_router, prefix="/api/v1/logs", tags=["logs"])
app.include_router(quotas_router, prefix="/api/v1/quotas", tags=["quotas"])
app.include_router(reports_router, prefix="/api/v1/reports", tags=["reports"])
app.include_router(settings_router, prefix="/api/v1/settings", tags=["settings"])

# 前端产物由后端托管，Electron 主窗口直接加载同源地址，避免 file:// 下的
# 相对路径与 CORS 问题。开发态不设置该变量，前端仍由 vite dev server 提供。
dist_dir = Path(settings.FRONTEND_DIST) if settings.FRONTEND_DIST else None
dist_ready = bool(dist_dir and (dist_dir / "index.html").is_file())


@app.on_event("startup")
def create_tables() -> None:
    """启动时按当前 Model 建表；SQLite 文件所在目录不存在时先创建。"""
    db_path = settings.DATABASE_URL.removeprefix("sqlite:///")
    if db_path and not db_path.startswith(":memory:"):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)
    ensure_columns()


# 已上线的表需要补列时在这里登记：SQLite 的 create_all 不会修改已存在的表，
# 不补列的话老库升级后一访问就报 no such column。
_COLUMN_ADDITIONS: dict[str, dict[str, str]] = {
    "login_sessions": {"oauth_state": "VARCHAR"},
    "accounts": {"phone_hint": "VARCHAR"},
}


def ensure_columns() -> None:
    """幂等补列。只做「加列」，不做改类型与删列——那类变更必须重建库。"""
    with engine.begin() as conn:
        for table, columns in _COLUMN_ADDITIONS.items():
            existing = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")}
            for name, ddl in columns.items():
                if name not in existing:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


@app.get("/")
def read_root():
    if dist_ready and dist_dir is not None:
        return FileResponse(dist_dir / "index.html")
    return {"message": "Hello World"}


if dist_ready and dist_dir is not None:
    if (dist_dir / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist_dir / "assets"), name="assets")

    @app.get("/{path:path}")
    def serve_spa(path: str):
        """静态文件优先，其余路径回落到 index.html，交给前端路由处理。"""
        target = dist_dir / path
        if path and target.is_file():
            return FileResponse(target)
        return FileResponse(dist_dir / "index.html")
