/**
 * 额度与用量报表接口封装。
 */
import { post } from './request';
import type { QuotaReportSummary } from '../types/report';

/** `days` 为 null 表示全部时间。 */
export function getQuotaReport(days: number | null): Promise<QuotaReportSummary> {
  return post<QuotaReportSummary>('/reports/quota', { days });
}
