/**
 * 额度与用量报表类型，字段与 backend/src/agent_manager/schemas/reports.py 对齐。
 */

export interface PlatformOverview {
  platform: string;
  accounts: number;
  refreshed_accounts: number;
  remaining_total: number | null;
  unit: string | null;
  refreshed_at: string | null;
}

export interface QuotaGroupReport {
  quota_type: string | null;
  total: number | null;
  remaining: number | null;
  used: number | null;
  unit: string | null;
  period_used: number | null;
}

export interface AccountQuotaReport {
  account_id: string;
  account_name: string;
  platform: string;
  enabled: boolean;
  status: string;
  refreshed_at: string | null;
  remaining_total: number | null;
  used_total: number | null;
  period_used: number | null;
  groups: QuotaGroupReport[];
}

export interface CheckinSummary {
  total: number;
  success: number;
  already: number;
  failed: number;
  reward_total: number | null;
}

export interface QuotaReportSummary {
  generated_at: string;
  days: number | null;
  platforms: PlatformOverview[];
  accounts: AccountQuotaReport[];
  checkins: CheckinSummary;
}
