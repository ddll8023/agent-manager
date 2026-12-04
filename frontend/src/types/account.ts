/**
 * 账号相关类型，字段与 backend/src/agent_manager/schemas/accounts.py 保持一致。
 */
import type { LoginMode } from './login';

/** 平台标识。后端存自由字符串，这里按首期支持范围给出可选项。 */
export type Platform = 'WorkBuddy' | 'TRAE';

/** 账号状态，见设计文档 2.3。 */
export type AccountStatus = 'ACTIVE' | 'DISABLED' | 'EXPIRED' | 'ERROR' | 'UNKNOWN';

/** 凭据来源，与 backend/src/agent_manager/schemas/credential.py 对齐。 */
export type CredentialKind = 'manual' | 'cookie';

/** 读取侧可见的凭据元信息，不含任何凭据内容。 */
export interface CredentialSummary {
  kind: CredentialKind;
  captured_at: string;
  expires_at: string | null;
  has_secret: boolean;
}

export interface Account {
  id: string;
  platform: string;
  name: string;
  account_identifier: string;
  credential_id: string | null;
  credential_summary: CredentialSummary | null;
  status: AccountStatus;
  enabled: boolean;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface AccountCreatePayload {
  platform: string;
  name: string;
  account_identifier: string;
  notes?: string | null;
  /** 明文凭据，仅入参；后端加密后只回传 credential_id */
  credential?: string;
}

export interface AccountUpdatePayload {
  name?: string;
  account_identifier?: string;
  /** 传入即覆盖凭据密文 */
  credential?: string;
  status?: AccountStatus;
  enabled?: boolean;
  notes?: string | null;
}

/** 平台展示名，未收录的平台直接回显原值。 */
export const PLATFORM_LABELS: Record<string, string> = {
  WorkBuddy: 'WorkBuddy',
  TRAE: 'TRAE Agent',
};

/** 平台选项：仅两项，界面用单选组平铺，不做下拉。 */
export const PLATFORM_OPTIONS: { value: string; label: string }[] = [
  { value: 'WorkBuddy', label: 'WorkBuddy' },
  { value: 'TRAE', label: 'TRAE Agent' },
];

/** 状态展示名与标签样式。 */
export const STATUS_META: Record<AccountStatus, { label: string; tone: string }> = {
  ACTIVE: { label: '正常', tone: 'ok' },
  DISABLED: { label: '已停用', tone: 'mute' },
  EXPIRED: { label: '凭据失效', tone: 'err' },
  ERROR: { label: '异常', tone: 'err' },
  UNKNOWN: { label: '未知', tone: 'mute' },
};

/** 取状态展示元数据；后端存的是自由字符串，未知值按「未知」处理而不是抛错。 */
export function getStatusMeta(status: string): { label: string; tone: string } {
  return STATUS_META[status as AccountStatus] ?? STATUS_META.UNKNOWN;
}

/** 凭据来源展示名。 */
export const CREDENTIAL_KIND_LABELS: Record<CredentialKind, string> = {
  manual: '手工录入',
  cookie: '浏览器会话',
};

/** 凭据是否已过期；无过期时间视为长期有效。 */
export function isCredentialExpired(summary: CredentialSummary): boolean {
  return summary.expires_at !== null && new Date(summary.expires_at).getTime() <= Date.now();
}

/** 平台声明，由 /accounts/platforms 下发。 */
export interface PlatformInfo {
  key: string;
  display_name: string;
  login_modes: LoginMode[];
  /** 平台自身具备的能力，属于声明 */
  capabilities: string[];
  /** 本机实测通过的能力；不在其中的能力不得渲染成可用功能 */
  verified_capabilities: string[];
  login_url: string | null;
}
