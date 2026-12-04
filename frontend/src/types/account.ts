/**
 * 账号相关类型，字段与 backend/src/agent_manager/schemas/accounts.py 保持一致。
 */
import type { LoginMode } from './login';

/** 平台标识。后端存自由字符串，这里按首期支持范围给出可选项。 */
export type Platform = 'WorkBuddy' | 'TRAE';

/** 账号状态，见设计文档 2.3。 */
export type AccountStatus = 'ACTIVE' | 'DISABLED' | 'EXPIRED' | 'ERROR' | 'UNKNOWN';

/** 凭据来源，与 backend/src/agent_manager/schemas/credential.py 对齐。 */
export type CredentialKind = 'manual' | 'cookie' | 'oauth' | 'token';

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
  /** 打码手机号，如 153****8976；仅 oauth 授权能提供 */
  phone_hint: string | null;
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
  /** 留空则由后端按「平台-序号」生成占位名 */
  name?: string;
  /** 留空表示未识别，界面显示占位标签 */
  account_identifier?: string;
  notes?: string | null;
}

export interface AccountUpdatePayload {
  name?: string;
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

/** 平台视觉元数据：角标缩写与配色变体，供分组头、首页平台卡、筛选项共用。 */
export interface PlatformMeta {
  /** 展示名，未收录平台回显原值 */
  label: string;
  /** 角标缩写，最长两位 */
  badge: string;
  /** 配色变体，对应 tokens.css 里的 .plat-badge--<tone> */
  tone: 'wb' | 'trae' | 'neutral';
}

/** 已收录平台的角标配置；新增平台在此登记一行即可，界面无需改动。 */
const PLATFORM_META: Record<string, { badge: string; tone: PlatformMeta['tone'] }> = {
  WorkBuddy: { badge: 'WB', tone: 'wb' },
  TRAE: { badge: 'TR', tone: 'trae' },
};

/**
 * 取平台展示元数据。后端平台字段是自由字符串，
 * 未收录平台回退为名称前两字母 + 中性色，避免借用品牌色造成误读。
 */
export function getPlatformMeta(platform: string): PlatformMeta {
  const meta = PLATFORM_META[platform];
  return {
    label: PLATFORM_LABELS[platform] ?? platform,
    badge: meta?.badge ?? platform.slice(0, 2).toUpperCase(),
    tone: meta?.tone ?? 'neutral',
  };
}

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

/** 凭据来源。`oauth` 为当前唯一写入形态；manual / cookie 仅用于读回历史数据。 */
export const CREDENTIAL_KIND_LABELS: Record<CredentialKind, string> = {
  manual: '手工录入',
  cookie: '浏览器会话',
  oauth: 'OAuth 授权',
  token: '访问令牌',
};

/**
 * 凭据是否已过期；无过期时间视为长期有效。
 *
 * 后端存的是 naive UTC，直接 `new Date` 会按本地时区解析，比真实时间早 8 小时，
 * 于是刚签发的令牌被判成「已过期」。没有时区标记时补 `Z` 再比较。
 */
export function isCredentialExpired(summary: CredentialSummary): boolean {
  if (summary.expires_at === null) {
    return false;
  }
  const raw = summary.expires_at;
  const normalized = raw.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(raw) ? raw : `${raw}Z`;
  const expiresAt = new Date(normalized).getTime();
  if (Number.isNaN(expiresAt)) {
    return false;
  }
  return expiresAt <= Date.now();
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
