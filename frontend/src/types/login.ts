/**
 * 登录会话类型，字段与 backend/src/agent_manager/schemas/logins.py 对齐。
 */

/** 登录方式。oauth 为插件授权（WorkBuddy），external 为窗口登录回传 Cookie（TRAE、Qoder CN）。 */
export type LoginMode = 'oauth' | 'external';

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
  /** 历史会话可能是 manual / cookie，按字符串接收，不做枚举约束 */
  mode: string;
  status: LoginStatus;
  /** 仅 oauth 会话的首次响应携带，外壳据此打开登录页 */
  auth_url?: string | null;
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
