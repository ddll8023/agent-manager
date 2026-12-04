/**
 * 登录窗口内的身份探测。
 *
 * 只读页面自身可访问的数据：localStorage / sessionStorage、页面文本、cookie。
 * 不调用平台接口，也不读本地登录态文件——WorkBuddy 桌面端的登录态是加密信封，
 * 但页面在登录窗口内跑起来之后，页面自己有可用凭据，从它身上取身份最直接。
 *
 * 只回传命中的候选（邮箱 / 用户名 / uid），不回传原始存储内容：整包回传
 * 等于把页面数据复制一份到后端。命中失败返回 null，由界面降级为「待登录确认」。
 */
import type { BrowserWindow } from 'electron';

export interface IdentityHints {
  email?: string;
  username?: string;
  uid?: string;
}

/**
 * 在页面主世界执行的探测脚本。
 *
 * 优先级：结构化字段（JSON 里的 email/username/uid）→ 任意字符串里的邮箱 →
 * 页面标题与可见文本 → cookie。越靠前越可靠，DOM 文本最易碎，放后面。
 */
const PROBE_SCRIPT = String.raw`(() => {
  const EMAIL = /[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}/;
  const out = { email: null, username: null, uid: null, sources: [] };
  const clean = (v) => String(v).trim().slice(0, 120);
  const pick = (obj, keys) => {
    if (!obj || typeof obj !== 'object') return null;
    const lower = keys.map((k) => k.toLowerCase());
    for (const key of Object.keys(obj)) {
      const value = obj[key];
      if (typeof value === 'string' && value.trim() && lower.includes(key.toLowerCase())) {
        return value.trim();
      }
    }
    return null;
  };

  const stores = [];
  try {
    for (let i = 0; i < localStorage.length; i += 1) {
      const k = localStorage.key(i);
      stores.push([k, localStorage.getItem(k)]);
    }
  } catch (e) {}
  try {
    for (let i = 0; i < sessionStorage.length; i += 1) {
      const k = sessionStorage.key(i);
      stores.push([k, sessionStorage.getItem(k)]);
    }
  } catch (e) {}

  for (const [k, raw] of stores) {
    if (!raw || raw.length > 200000) continue;
    if (raw[0] === '{' || raw[0] === '[') {
      let parsed = null;
      try { parsed = JSON.parse(raw); } catch (e) { parsed = null; }
      const target = Array.isArray(parsed) ? parsed[0] : parsed;
      if (target && typeof target === 'object') {
        if (!out.email) {
          const value = pick(target, ['email', 'mail', 'useremail', 'accountemail']);
          if (value && EMAIL.test(value)) { out.email = clean(value); out.sources.push('field:' + k); }
        }
        if (!out.username) {
          const value = pick(target, ['username', 'nickname', 'displayname', 'loginname', 'preferred_username', 'name']);
          if (value && value.length <= 64) { out.username = clean(value); out.sources.push('field:' + k); }
        }
        if (!out.uid) {
          const value = pick(target, ['uid', 'userid', 'user_id', 'sub', 'accountid', 'account_id']);
          if (value && value.length <= 64) { out.uid = clean(value); out.sources.push('field:' + k); }
        }
      }
    }
    if (!out.email) {
      const matched = String(raw).match(EMAIL);
      if (matched) { out.email = clean(matched[0]); out.sources.push('storage:' + k); }
    }
  }

  if (!out.email) {
    const text = String(document.title || '') + ' ' +
      String((document.body && document.body.innerText) || '').slice(0, 20000);
    const matched = text.match(EMAIL);
    if (matched) { out.email = clean(matched[0]); out.sources.push('dom'); }
  }

  if (!out.email) {
    try {
      const matched = String(document.cookie || '').match(EMAIL);
      if (matched) { out.email = clean(matched[0]); out.sources.push('cookie'); }
    } catch (e) {}
  }

  return JSON.stringify(out);
})()`;

const PROBE_TIMEOUT = 3000;

/**
 * 在已登录窗口里执行探测，超时或异常一律视为「没取到」。
 *
 * 探测失败不能阻断登录：Cookie 已经拿到，身份只是可读性增强。
 */
export async function probeIdentity(win: BrowserWindow): Promise<IdentityHints | null> {
  if (win.isDestroyed() || win.webContents.isDestroyed()) {
    return null;
  }
  try {
    const raw = await Promise.race([
      win.webContents.executeJavaScript(PROBE_SCRIPT, true),
      new Promise<null>((resolve) => setTimeout(() => resolve(null), PROBE_TIMEOUT)),
    ]);
    if (typeof raw !== 'string' || !raw.trim()) {
      return null;
    }
    const parsed = JSON.parse(raw) as IdentityHints & { sources?: string[] };
    const hints: IdentityHints = {};
    if (parsed.email) hints.email = parsed.email;
    if (parsed.username) hints.username = parsed.username;
    if (parsed.uid) hints.uid = parsed.uid;
    return Object.keys(hints).length ? hints : null;
  } catch (error) {
    console.error('[login] 身份探测失败：', (error as Error).message);
    return null;
  }
}
