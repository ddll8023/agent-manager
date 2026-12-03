/**
 * 登录会话接口封装。
 * 会话标识走查询参数，与账号接口保持一致。
 */
import { post } from './request';
import type { LoginSession, LoginStartPayload } from '../types/login';

/** 发起登录会话；外部窗口方式立即返回 awaiting_user，随后轮询。 */
export function startLogin(payload: LoginStartPayload): Promise<LoginSession> {
  return post<LoginSession>('/logins/start', payload);
}

/** 提交手工粘贴的 Cookie，仅 cookie 方式的会话接受。 */
export function submitCookie(sessionId: string, cookie: string): Promise<LoginSession> {
  return post<LoginSession>('/logins/submit', { session_id: sessionId, cookie });
}

/** 查询会话状态。 */
export function pollLogin(sessionId: string): Promise<LoginSession> {
  return post<LoginSession>('/logins/poll', undefined, { session_id: sessionId });
}

/** 取消会话；关闭弹窗时调用，避免浏览器继续空跑。 */
export function cancelLogin(sessionId: string): Promise<LoginSession> {
  return post<LoginSession>('/logins/cancel', undefined, { session_id: sessionId });
}
