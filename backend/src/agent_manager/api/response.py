"""
API 响应包装工具，统一接口返回格式。
"""
from typing import Any, Generic, TypeVar, Optional
from pydantic import BaseModel

T = TypeVar("T")

class ApiResponse(BaseModel, Generic[T]):
    code: int = 200
    message: str = "success"
    data: Optional[T] = None

def success(data: Any = None, message: str = "success") -> ApiResponse:
    return ApiResponse(code=200, message=message, data=data)

def error(message: str, code: int = 400) -> ApiResponse:
    return ApiResponse(code=code, message=message, data=None)
