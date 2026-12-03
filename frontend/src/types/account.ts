/**
 * 账号相关类型，字段与 backend/src/agent_manager/schemas/accounts.py 保持一致。
 */

/** 平台标识。后端存自由字符串，这里按首期支持范围给出可选项。 */
export type Platform = 'WorkBuddy' | 'TRAE';

/** 账号状态，见设计文档 2.3。 */
export type AccountStatus = 'ACTIVE' | 'DISABLED' | 'EXPIRED' | 'ERROR' | 'UNKNOWN';

export interface Account {
  id: string;
  platform: string;
  name: string;
  account_identifier: string;
  credential_id: string | null;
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
