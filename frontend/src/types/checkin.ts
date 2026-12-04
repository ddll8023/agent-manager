/**
 * 签到相关类型，字段与 backend/src/agent_manager/schemas/checkins.py 保持一致。
 */

/** 平台实时状态。error 有值时其余字段按未知处理。 */
export interface CheckinStatus {
  account_id: string;
  /** 领取接口是否已在本机实测通过；false 时界面标注「未实测」 */
  claim_verified: boolean;
  active: boolean;
  checked_in: boolean;
  streak_days: number | null;
  daily_credit: number | null;
  today_credit: number | null;
  total_credits: number | null;
  activity_name: string | null;
  claim_button_text: string | null;
  start_time: string | null;
  end_time: string | null;
  week_progress: boolean[];
  error: string | null;
}

/** 一次签到尝试的记录。 */
export interface CheckinRecord {
  id: string;
  account_id: string;
  /** success / already_checked / failed / unsupported */
  status: string;
  reward_value: number | null;
  reward_unit: string | null;
  /** manual / auto */
  source: string;
  message: string | null;
  attempted_at: string;
}

export interface CheckinRecordPage {
  items: CheckinRecord[];
  total: number;
  page: number;
  page_size: number;
}

/** 签到结果：outcome 为平台语义，record 为落库记录。 */
export interface CheckinResult {
  account_id: string;
  /** success / already / ineligible / inactive */
  outcome: string;
  credit: number | null;
  streak_days: number | null;
  message: string;
  record: CheckinRecord | null;
}

/** 记录状态展示名与标签色调。 */
export const CHECKIN_STATUS_META: Record<string, { label: string; tone: string }> = {
  success: { label: '签到成功', tone: 'ok' },
  already_checked: { label: '今日已签', tone: 'mute' },
  failed: { label: '失败', tone: 'err' },
  unsupported: { label: '不支持', tone: 'mute' },
};

export function getCheckinStatusMeta(status: string): { label: string; tone: string } {
  return CHECKIN_STATUS_META[status] ?? { label: status, tone: 'mute' };
}

/** 签到结果的提示文案，成功与各类拒绝分别给出口径。 */
export function describeCheckinResult(result: CheckinResult): string {
  switch (result.outcome) {
    case 'success':
      return result.credit === null ? result.message : `${result.message}，获得 ${result.credit} 积分`;
    case 'already':
      return result.message || '今日已签到，无需重复领取';
    case 'ineligible':
      return result.message || '当前账号不满足签到条件';
    case 'inactive':
      return result.message || '签到活动未开放';
    default:
      return result.message;
  }
}
