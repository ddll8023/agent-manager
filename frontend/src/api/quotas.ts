/**
 * 额度接口封装。
 *
 * `refreshQuota` 会触发后端真实调用平台，`listQuotas` 只读本地快照：
 * 页面打开走 list，用户点刷新才走 refresh。
 */
import { post } from './request';
import type { AccountQuota, QuotaSnapshot } from '../types/quota';

/** 读取本地最新快照；不传账号表示全部。 */
export function listQuotas(accountId?: string): Promise<AccountQuota[]> {
  return post<AccountQuota[]>('/quotas/list', undefined, accountId ? { account_id: accountId } : undefined);
}

/** 查询平台额度并写快照，返回本次写入的分组。 */
export function refreshQuota(accountId: string): Promise<QuotaSnapshot[]> {
  return post<QuotaSnapshot[]>('/quotas/refresh', undefined, { account_id: accountId });
}
