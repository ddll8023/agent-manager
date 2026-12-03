/**
 * HTTP 请求层。
 *
 * 后端所有接口统一返回 `{code, message, data}`（见 backend/api/response.py），
 * 这里负责解包 data 与把非 200 的业务码转成可捕获的 ApiError，
 * 视图层只需处理成功值与错误文案。
 */
import axios, { AxiosError } from 'axios';

/** 后端统一响应体。 */
export interface ApiResponse<T> {
  code: number;
  message: string;
  data: T | null;
}

/** 业务或传输错误，code 为后端业务码或 HTTP 状态码。 */
export class ApiError extends Error {
  readonly code: number;

  constructor(code: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
  }
}

const http = axios.create({
  baseURL: '/api/v1',
  timeout: 15000,
  headers: { 'Content-Type': 'application/json' },
});

// 非 2xx 响应由后端异常处理器输出同样的结构，统一转成 ApiError
http.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiResponse<unknown>>) => {
    const body = error.response?.data;
    if (body && typeof body.code === 'number') {
      return Promise.reject(new ApiError(body.code, body.message));
    }
    const status = error.response?.status ?? 0;
    return Promise.reject(new ApiError(status, error.message || '请求失败'));
  },
);

/** POST 请求并按统一结构解包，业务码非 200 时抛出 ApiError。 */
export async function post<T>(
  url: string,
  payload?: unknown,
  params?: Record<string, unknown>,
): Promise<T> {
  const response = await http.post<ApiResponse<T>>(url, payload, { params });
  const { code, message, data } = response.data;
  if (code !== 200) {
    throw new ApiError(code, message);
  }
  return data as T;
}

export default http;
