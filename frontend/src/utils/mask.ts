/**
 * 账号标识脱敏。
 *
 * 只有两类标识需要遮：邮箱（含域名，能直接定位到人）与长数字串（手机号、平台 uid）。
 * 昵称是平台给出的可读名，遮掉反而看不出是谁——`dioss` 被遮成 `di***ss` 只增加噪声，
 * 不增加安全性。
 *
 * 账号页与首页共用这一处实现：两处各写一份时，规则迟早会漂移。
 */
export function maskIdentifier(identifier: string): string {
  if (!identifier) {
    return '';
  }
  const at = identifier.indexOf('@');
  if (at > 0) {
    return `${identifier.slice(0, Math.min(2, at))}***${identifier.slice(at)}`;
  }
  if (/^\d{8,}$/.test(identifier)) {
    return `${identifier.slice(0, 3)}***${identifier.slice(-2)}`;
  }
  return identifier;
}
