/**
 * 操作日志接口封装。
 * 筛选条件走请求体（字段多），符合后端 /logs/list 的入参设计。
 */
import { post } from './request';
import type { LogExport, LogOperation, LogPage, LogQuery, OperationLog } from '../types/log';

/** 分页查询日志。 */
export function listLogs(query: LogQuery): Promise<LogPage> {
  return post<LogPage>('/logs/list', query);
}

/** 操作类型选项，用于筛选下拉。 */
export function listLogOperations(): Promise<LogOperation[]> {
  return post<LogOperation[]>('/logs/operations');
}

/** 单条日志详情，含完整说明文本。 */
export function getLog(logId: string): Promise<OperationLog> {
  return post<OperationLog>('/logs/detail', undefined, { log_id: logId });
}

/** 按当前筛选条件导出 CSV。 */
export function exportLogs(query: LogQuery): Promise<LogExport> {
  return post<LogExport>('/logs/export', query);
}
