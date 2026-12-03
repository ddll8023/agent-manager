/**
 * 账号接口封装，覆盖后端已实现的接口。
 * 后端把 account_id 定义为查询参数，因此统一走 params 而非路径变量。
 */
import { post } from './request';
import type { Account, AccountCreatePayload, AccountUpdatePayload, PlatformInfo } from '../types/account';

/** 获取全部账号。 */
export function listAccounts(): Promise<Account[]> {
  return post<Account[]>('/accounts/list');
}

/** 获取平台清单与能力声明。 */
export function getPlatforms(): Promise<PlatformInfo[]> {
  return post<PlatformInfo[]>('/accounts/platforms');
}

/** 获取单个账号详情。 */
export function getAccount(accountId: string): Promise<Account> {
  return post<Account>('/accounts/get', undefined, { account_id: accountId });
}

/** 新增账号。 */
export function createAccount(payload: AccountCreatePayload): Promise<Account> {
  return post<Account>('/accounts/create', payload);
}

/** 修改账号。 */
export function updateAccount(accountId: string, payload: AccountUpdatePayload): Promise<Account> {
  return post<Account>('/accounts/update', payload, { account_id: accountId });
}

/** 删除账号。 */
export function deleteAccount(accountId: string): Promise<null> {
  return post<null>('/accounts/delete', undefined, { account_id: accountId });
}
