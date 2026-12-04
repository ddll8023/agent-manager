/**
 * 时间展示工具。
 *
 * 后端返回的是 naive UTC（`datetime.utcnow()` 序列化后不带时区），
 * 直接 `new Date("2026-12-04T02:50:00")` 会被浏览器当成本地时间，
 * 于是界面上比真实时间早 8 小时。这里统一按 UTC 解析再转本地。
 */

/** 把后端的 UTC 时间串格式化为本地 `YYYY-MM-DD HH:mm`。 */
export function toLocalMinute(value: string | null | undefined): string {
  if (!value) {
    return '';
  }
  const normalized = value.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(value) ? value : `${value}Z`;
  const date = new Date(normalized);
  if (Number.isNaN(date.getTime())) {
    // 解析失败时退回原串的直观截断，避免界面出现 Invalid Date
    return value.replace('T', ' ').slice(0, 16);
  }
  const pad = (input: number) => String(input).padStart(2, '0');
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ` +
    `${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}

/** 秒级精度版本，用于日志列表。 */
export function toLocalSecond(value: string | null | undefined): string {
  if (!value) {
    return '';
  }
  const normalized = value.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(value) ? value : `${value}Z`;
  const date = new Date(normalized);
  if (Number.isNaN(date.getTime())) {
    return value.replace('T', ' ').slice(0, 19);
  }
  const pad = (input: number) => String(input).padStart(2, '0');
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ` +
    `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
  );
}
