/**
 * 操作日志相关类型，字段与 backend/src/agent_manager/schemas/logs.py 对齐。
 */

/** 日志状态只有两种：成功与失败。 */
export type LogStatus = 'success' | 'failed';

export interface OperationLog {
  id: string;
  account_id: string | null;
  /** 账号已删除时后端返回 null，界面回落到 account_id 或「—」 */
  account_name: string | null;
  operation: string;
  operation_label: string;
  status: LogStatus;
  message: string | null;
  created_at: string;
}

export interface LogQuery {
  account_id?: string | null;
  operation?: string | null;
  status?: string | null;
  keyword?: string | null;
  page: number;
  page_size: number;
}

export interface LogPage {
  items: OperationLog[];
  total: number;
  page: number;
  page_size: number;
}

/** 操作类型选项，由 /logs/operations 下发，避免前端硬编码枚举。 */
export interface LogOperation {
  key: string;
  label: string;
}

/** 状态展示元数据；未知取值按「未知」处理而不抛错。 */
export const LOG_STATUS_META: Record<string, { label: string; tone: string }> = {
  success: { label: '成功', tone: 'ok' },
  failed: { label: '失败', tone: 'err' },
};

export function getLogStatusMeta(status: string): { label: string; tone: string } {
  return LOG_STATUS_META[status] ?? { label: status || '未知', tone: 'mute' };
}
