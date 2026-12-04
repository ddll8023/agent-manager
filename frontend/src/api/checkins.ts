/**
 * 签到接口封装。
 *
 * 状态查询会打平台接口，签到会真实领取当日额度，历史记录只读本地。
 * 三者分开，界面刷新状态时不会误触签到。
 */
import { post } from './request';
import type { CheckinRecordPage, CheckinResult, CheckinStatus } from '../types/checkin';

/** 全部账号的今日签到状态。 */
export function getCheckinOverview(): Promise<CheckinStatus[]> {
  return post<CheckinStatus[]>('/checkins/overview');
}

/** 单账号今日签到状态。 */
export function getCheckinStatus(accountId: string): Promise<CheckinStatus> {
  return post<CheckinStatus>('/checkins/status', undefined, { account_id: accountId });
}

/** 执行签到。已签到、不满足条件按正常结果返回。 */
export function claimCheckin(accountId: string): Promise<CheckinResult> {
  return post<CheckinResult>('/checkins/claim', undefined, { account_id: accountId });
}

/** 签到历史，最新在前。 */
export function listCheckinRecords(
  payload: { account_id?: string; page?: number; page_size?: number } = {},
): Promise<CheckinRecordPage> {
  return post<CheckinRecordPage>('/checkins/records', payload);
}
