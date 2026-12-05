/**
 * 额度相关类型，字段与 backend/src/agent_manager/schemas/quotas.py 保持一致。
 */
export interface QuotaSnapshot {
  id: string;
  account_id: string;
  /** 平台分组标识，如 plan_base / plan_bonus / addon / benefit */
  quota_type: string | null;
  total: number | null;
  remaining: number | null;
  used: number | null;
  unit: string | null;
  fetched_at: string;
}

/** 单账号的最新一批快照；fetched_at 为空表示从未刷新。 */
export interface AccountQuota {
  account_id: string;
  fetched_at: string | null;
  /** 仅在所有分组单位一致时由后端给出，否则为 null */
  remaining_total: number | null;
  snapshots: QuotaSnapshot[];
}

/** 一次刷新对应的历史批次，按 fetched_at 升序。 */
export interface QuotaHistoryBatch {
  fetched_at: string;
  remaining_total: number | null;
  snapshots: QuotaSnapshot[];
}

/** 额度分组展示名；平台新增分组时回显原始标识。 */
const QUOTA_TYPE_LABELS: Record<string, string> = {
  plan_base: '套餐基础',
  plan_bonus: '套餐赠送',
  addon: '购买积分',
  benefit: '平台奖励',
  // TRAE 只给一个总额度窗口，不分包
  credit: '积分余额',
  // Qoder CN 按网页额度明细的三类资源块汇总
  qoder_plan: '套餐额度',
  qoder_addon: '资源包',
  qoder_org: '组织资源包',
};

export function quotaTypeLabel(type: string | null): string {
  if (!type) {
    return '额度';
  }
  return QUOTA_TYPE_LABELS[type] ?? type;
}

/** 额度单位展示名。平台返回 credits，界面统一显示为「积分」。 */
export function quotaUnitLabel(unit: string | null): string {
  if (!unit) {
    return '';
  }
  return unit === 'credits' ? '积分' : unit;
}

/**
 * 额度的紧凑展示：最多两位小数并去掉尾随 0。
 * 平台返回的原始值形如 766.51000134，直出会撑满卡片。
 */
export function formatQuota(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return '—';
  }
  return value.toFixed(2).replace(/\.?0+$/, '');
}
