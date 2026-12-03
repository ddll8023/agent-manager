"""
应用入口，负责创建 FastAPI 实例、注册中间件、异常处理器与路由，并在启动时完成建表。

建表只使用当前 Model 定义生成完整 Schema，不引入数据库迁移链。
"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.accounts import router as accounts_router
from .api.response import register_exception_handlers
from .core.config import settings
from .db.session import Base, engine
from .models.account import Account  # noqa: F401  导入以注册到 Base.metadata
from .models.credential import Credential  # noqa: F401  导入以注册到 Base.metadata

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


@app.on_event("startup")
def create_tables() -> None:
    """启动时按当前 Model 建表；SQLite 文件所在目录不存在时先创建。"""
    db_path = settings.DATABASE_URL.removeprefix("sqlite:///")
    if db_path and not db_path.startswith(":memory:"):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)


@app.get("/")
def read_root():
    return {"message": "Hello World"}
