/**
 * 系统设置相关类型，字段与 backend/src/agent_manager/schemas/settings.py 对齐。
 */

export interface SettingItem {
  key: string;
  label: string;
  /** 值类型，目前只有 int；前端按此渲染控件 */
  kind: string;
  value: string;
  default: string;
  description: string;
  minimum: number | null;
  maximum: number | null;
  updated_at: string | null;
}

/** 本地运行环境落点，不含凭据内容。 */
export interface RuntimeInfo {
  database_path: string;
  database_size: number;
  /** env 表示由环境变量提供，file 表示使用密钥文件 */
  secret_key_source: 'env' | 'file';
  secret_key_file: string;
  secret_key_exists: boolean;
  log_count: number;
}

export interface SettingsOverview {
  settings: SettingItem[];
  runtime: RuntimeInfo;
}

/** 字节数转可读文本，用于展示数据库体积。 */
export function formatBytes(size: number): string {
  if (size <= 0) {
    return '0 B';
  }
  const units = ['B', 'KB', 'MB', 'GB'];
  const index = Math.min(units.length - 1, Math.floor(Math.log(size) / Math.log(1024)));
  const value = size / 1024 ** index;
  return `${value.toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}
