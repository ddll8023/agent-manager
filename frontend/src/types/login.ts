/**
 * 登录会话类型，字段与 backend/src/agent_manager/schemas/logins.py 对齐。
 */

/** 登录方式，与后端 adapters.base.LoginMode 一致。external 由桌面外壳开窗口完成。 */
export type LoginMode = 'manual' | 'cookie' | 'external';

/** 会话状态。 */
export type LoginStatus =
  | 'pending'
  | 'awaiting_user'
  | 'verifying'
  | 'success'
  | 'failed'
  | 'expired';

/** 失败原因分类。 */
export type LoginFailure = 'expired' | 'risk_blocked' | 'credential_invalid' | 'network';

export interface LoginSession {
  id: string;
  platform: string;
  account_id: string | null;
  mode: LoginMode;
  status: LoginStatus;
  failure_reason: LoginFailure | null;
  message: string | null;
  expires_at: string | null;
}

export interface LoginStartPayload {
  platform: string;
  account_id: string;
  mode: LoginMode;
}

/** 终态之后不再轮询。 */
export const LOGIN_TERMINAL_STATUSES: LoginStatus[] = ['success', 'failed', 'expired'];

/** 失败原因展示文案。 */
export const LOGIN_FAILURE_LABELS: Record<LoginFailure, string> = {
  expired: '登录超时',
  risk_blocked: '触发平台风控，请人工完成一次登录',
  credential_invalid: '凭据无效',
  network: '网络或浏览器依赖异常',
};
