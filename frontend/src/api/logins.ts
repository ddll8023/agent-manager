/**
 * 登录会话接口封装。
 * 会话标识走查询参数，与账号接口保持一致。
 *
 * 不封装 `/logins/submit`：该接口只由 Electron 主进程直接调用，
 * 渲染层没有回传 Cookie 的入口。
 */
import { post } from './request';
import type { LoginSession, LoginStartPayload } from '../types/login';

/** 发起登录会话；外部窗口方式立即返回 awaiting_user，随后轮询。 */
export function startLogin(payload: LoginStartPayload): Promise<LoginSession> {
  return post<LoginSession>('/logins/start', payload);
}

/** 查询会话状态。 */
export function pollLogin(sessionId: string): Promise<LoginSession> {
  return post<LoginSession>('/logins/poll', undefined, { session_id: sessionId });
}

/** 取消会话；关闭弹窗时调用，避免浏览器继续空跑。 */
export function cancelLogin(sessionId: string): Promise<LoginSession> {
  return post<LoginSession>('/logins/cancel', undefined, { session_id: sessionId });
}
