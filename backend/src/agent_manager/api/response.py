"""
API 响应包装工具，统一接口返回格式。

所有响应——包括 `HTTPException` 与请求体校验失败——都输出
`{code, message, data}`，客户端只需一套解析逻辑。HTTP 状态码保持原值，
不把业务错误降级成 200。
"""
from typing import Any, Generic, TypeVar, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

T = TypeVar("T")

class ApiResponse(BaseModel, Generic[T]):
    code: int = 200
    message: str = "success"
    data: Optional[T] = None

def success(data: Any = None, message: str = "success") -> ApiResponse:
    return ApiResponse(code=200, message=message, data=data)

def error(message: str, code: int = 400) -> ApiResponse:
    return ApiResponse(code=code, message=message, data=None)

def _payload(message: str, code: int) -> dict:
    """把统一的响应模型转成可直接返回的字典。"""
    return error(message, code).model_dump()

def _format_validation_errors(exc: RequestValidationError) -> str:
    """把校验错误压缩成一行可读文案，如「account_identifier: Field required」。"""
    parts = []
    for item in exc.errors():
        # loc 首元素是 body/query 等来源，跳过；剩余部分用点连接成字段路径
        location = ".".join(str(x) for x in item.get("loc", ())[1:]) or "request"
        parts.append(f"{location}: {item.get('msg', 'invalid value')}")
    return "; ".join(parts) or "invalid request"

def register_exception_handlers(app: FastAPI) -> None:
    """注册异常处理器，保证错误响应与成功响应结构一致。"""

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        # fastapi.HTTPException 是 StarletteHTTPException 的子类，一处注册即可覆盖两者
        return JSONResponse(status_code=exc.status_code, content=_payload(str(exc.detail), exc.status_code))

    @app.exception_handler(RequestValidationError)
    async def _validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content=_payload(_format_validation_errors(exc), 422))
