/**
 * 登录窗口内的身份探测。
 *
 * 两条来源：主进程直接解 Cookie 值里的 JWT payload（`identityFromCookies`，
 * 不依赖页面渲染），以及在窗口内读页面自身可访问的数据——localStorage /
 * sessionStorage、页面文本、cookie，并重放页面自己请求过的用户信息接口。
 * 不读本地登录态文件：WorkBuddy 桌面端的登录态是加密信封。
 *
 * 身份探测只回传命中的候选（邮箱 / 用户名 / uid）与页面接口清单，不回传原始存储
 * 内容：整包回传等于把页面数据复制一份到后端。未命中时 `hints` 为 null，界面显示
 * 「未识别」。
 *
 * `probeToken()` 是例外：它要把令牌原文交给后端落库，因此回传令牌本身而不附带存储
 * 里的其它内容；写日志时只用位置、长度、前缀与过期时间。
 */
import type { BrowserWindow, Cookie } from 'electron';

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
const PROBE_SCRIPT = String.raw`(async () => {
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

  // 接口返回结构不确定，浅层递归找第一个命中的字符串字段
  const deepPick = (node, keys, depth) => {
    if (!node || typeof node !== 'object' || depth > 3) return null;
    const direct = pick(node, keys);
    if (direct) return direct;
    for (const key of Object.keys(node)) {
      const child = node[key];
      if (child && typeof child === 'object') {
        const found = deepPick(child, keys, depth + 1);
        if (found) return found;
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

  // 头像、账号入口上的 alt / aria-label / title 常直接是昵称，比 innerText 干净
  if (!out.username) {
    const UI_WORDS = ['登录', '登陆', '注册', '退出', '设置', '帮助', '首页', '消息', '头像', '用户中心', 'English'];
    const nodes = document.querySelectorAll('[class*=avatar],[class*=user],[class*=account],[class*=profile]');
    for (const node of Array.from(nodes).slice(0, 40)) {
      for (const attr of ['aria-label', 'title', 'alt']) {
        const value = String(node.getAttribute(attr) || '').trim();
        if (value.length >= 2 && value.length <= 32 && !UI_WORDS.some((w) => value.includes(w)) && !value.includes('@')) {
          out.username = clean(value);
          out.sources.push('dom-attr:' + attr);
          break;
        }
      }
      if (out.username) break;
    }
  }

  if (!out.email) {
    try {
      const matched = String(document.cookie || '').match(EMAIL);
      if (matched) { out.email = clean(matched[0]); out.sources.push('cookie'); }
    } catch (e) {}
  }

  // 兜底：重放页面自己请求过的用户信息接口。
  // 页面登录后必然拉过 profile/account 一类接口，直接复用它的 URL 与凭据，
  // 比猜接口路径可靠，也不会引入页面尚未发起的请求。
  const allApi = Array.from(new Set(
    performance.getEntriesByType('resource')
      .map((entry) => entry.name)
      .filter((url) => !/\.(js|css|png|jpe?g|gif|svg|ico|woff2?|ttf)(\?|$)/i.test(url))
      .map((url) => { try { const u = new URL(url); return u.pathname + (u.search ? '?…' : ''); } catch (e) { return url; } }),
  ));
  out.endpoints = allApi.slice(-40);

  if (!out.email) {
    const candidates = Array.from(new Set(
      performance.getEntriesByType('resource')
        .map((entry) => entry.name)
        .filter((url) => /(user|account|profile|member|login|info|me)/i.test(url))
        .filter((url) => !/\.(js|css|png|jpe?g|gif|svg|ico|woff2?)(\?|$)/i.test(url)),
    )).slice(-12);

    for (const url of candidates) {
      try {
        const res = await fetch(url, { credentials: 'include', headers: { accept: 'application/json' } });
        if (!res.ok) continue;
        const text = (await res.text()).slice(0, 20000);
        const matched = text.match(EMAIL);
        if (matched) { out.email = clean(matched[0]); out.sources.push('api:' + url); break; }
        if (!out.username) {
          let parsed = null;
          try { parsed = JSON.parse(text); } catch (e) { parsed = null; }
          const found = parsed ? deepPick(parsed, ['username', 'nickname', 'displayName', 'preferred_username'], 0) : null;
          if (found) { out.username = clean(found); out.sources.push('api-field:' + url); }
        }
      } catch (e) {}
    }
  }

  return JSON.stringify(out);
})()`;

const PROBE_TIMEOUT = 3000;

const EMAIL_RE = /[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}/;

/** JWT payload 里可能承载身份的字段，按可读性排序。 */
const JWT_EMAIL_KEYS = ['email', 'mail', 'preferred_username', 'upn'];
const JWT_NAME_KEYS = ['preferred_username', 'username', 'name', 'nickname', 'display_name', 'displayName'];
const JWT_UID_KEYS = ['sub', 'user_id', 'userId', 'uid', 'account_id', 'accountId'];

/**
 * 从 Cookie 值里取身份。
 *
 * 平台把登录态放在 cookie 里，值常常是 JWT（keycloak 一类直接就是 JWT），
 * 主进程拿到的 value 已是解密后的明文，因此无需页面上下文就能读出 email / sub。
 * 这条路径比 DOM 稳，优先尝试。
 */
export function identityFromCookies(cookies: Cookie[]): IdentityHints | null {
  for (const cookie of cookies) {
    const hints = fromCookieValue(cookie.value || '');
    if (hints) {
      return hints;
    }
  }
  return null;
}

function fromCookieValue(raw: string): IdentityHints | null {
  let value = raw.trim();
  if (!value) {
    return null;
  }
  // 部分平台把整段 JWT 做了 URL 编码
  if (value.includes('%2E') || value.startsWith('%')) {
    try {
      value = decodeURIComponent(value);
    } catch {
      /* 保持原值 */
    }
  }

  const jwt = decodeJwt(value);
  if (jwt) {
    return jwt;
  }
  const matched = value.match(EMAIL_RE);
  return matched ? { email: matched[0] } : null;
}

function decodeJwt(value: string): IdentityHints | null {
  const parts = value.split('.');
  if (parts.length !== 3 || !parts[1]) {
    return null;
  }
  let payload: Record<string, unknown>;
  try {
    const segment = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    payload = JSON.parse(Buffer.from(segment, 'base64').toString('utf8'));
  } catch {
    return null;
  }
  if (!payload || typeof payload !== 'object') {
    return null;
  }

  const read = (keys: string[]): string => {
    for (const key of keys) {
      const raw = payload[key];
      if (typeof raw === 'string' && raw.trim()) {
        return raw.trim();
      }
    }
    return '';
  };

  const hints: IdentityHints = {};
  const emailCandidate = read(JWT_EMAIL_KEYS);
  if (emailCandidate && EMAIL_RE.test(emailCandidate)) {
    hints.email = emailCandidate;
  }
  const nameCandidate = read(JWT_NAME_KEYS);
  if (nameCandidate && !EMAIL_RE.test(nameCandidate)) {
    hints.username = nameCandidate;
  }
  const uidCandidate = read(JWT_UID_KEYS);
  if (uidCandidate) {
    hints.uid = uidCandidate;
  }
  return Object.keys(hints).length ? hints : null;
}

/**
 * 在已登录窗口里执行探测，超时或异常一律视为「没取到」。
 *
 * 探测失败不能阻断登录：Cookie 已经拿到，身份只是可读性增强。
 */
export interface ProbeResult {
  hints: IdentityHints | null;
  /** 页面请求过的接口路径，仅在未命中身份时用于诊断 */
  endpoints: string[];
}

export async function probeIdentity(win: BrowserWindow): Promise<ProbeResult> {
  if (win.isDestroyed() || win.webContents.isDestroyed()) {
    return { hints: null, endpoints: [] };
  }
  try {
    const raw = await Promise.race([
      win.webContents.executeJavaScript(PROBE_SCRIPT, true),
      new Promise<null>((resolve) => setTimeout(() => resolve(null), PROBE_TIMEOUT)),
    ]);
    if (typeof raw !== 'string' || !raw.trim()) {
      return { hints: null, endpoints: [] };
    }
    const parsed = JSON.parse(raw) as IdentityHints & {
      sources?: string[];
      endpoints?: string[];
    };
    // 页面探测命中率不稳定，把来源与页面接口清单留给主进程日志，便于判断该抓哪个接口
    if (parsed.sources?.length) {
      console.log('[login] 页面身份探测命中：', parsed.sources.join(', '));
    } else if (parsed.endpoints?.length) {
      console.log('[login] 页面接口清单：\n' + parsed.endpoints.join('\n'));
    }
    const hints: IdentityHints = {};
    if (parsed.email) hints.email = parsed.email;
    if (parsed.username) hints.username = parsed.username;
    if (parsed.uid) hints.uid = parsed.uid;
    return {
      hints: Object.keys(hints).length ? hints : null,
      endpoints: parsed.endpoints ?? [],
    };
  } catch (error) {
    console.error('[login] 身份探测失败：', (error as Error).message);
    return { hints: null, endpoints: [] };
  }
}

/**
 * 令牌探测结果。
 *
 * `token` 是令牌原文，只经本机回环提交给后端落库；日志与诊断里一律只用
 * `location` / `key` / `length` / `prefix` / `expiresAt`，不得写入原文。
 */
export interface TokenProbe {
  /** 命中位置：localStorage / sessionStorage / cookie */
  location: string;
  /** 命中键名 */
  key: string;
  /** 令牌长度 */
  length: number;
  /** 令牌前缀，只用于判断类型 */
  prefix: string;
  /** JWT exp 解析出的过期时间（ISO），解析不到则缺省 */
  expiresAt?: string;
  /** 令牌原文，供后端落库使用 */
  token: string;
}

/**
 * 扫描页面存储与 cookie 中的 JWT。
 *
 * 用于验证「网页端能否直接给出访问令牌」。TRAE 的数据面鉴权走
 * `Authorization: Cloud-IDE-JWT`，会话 Cookie 里没有该值；若网页控制台把令牌
 * 写进 localStorage，就能省掉整条 OAuth 授权码实现。这里只做事实探测。
 */
const TOKEN_PROBE_SCRIPT = String.raw`(() => {
  const JWT = /^eyJ[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}$/;
  const found = [];
  const seen = new Set();

  const expOf = (token) => {
    try {
      const segment = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
      const padded = segment + '='.repeat((4 - (segment.length % 4)) % 4);
      const payload = JSON.parse(atob(padded));
      if (payload && typeof payload.exp === 'number') {
        return new Date(payload.exp * 1000).toISOString();
      }
    } catch (e) {}
    return null;
  };

  const take = (location, key, value) => {
    const token = String(value || '').trim();
    if (!JWT.test(token) || seen.has(token)) return;
    seen.add(token);
    const item = { location, key: String(key).slice(0, 60), length: token.length, prefix: token.slice(0, 12), token };
    const exp = expOf(token);
    if (exp) item.expiresAt = exp;
    found.push(item);
  };

  // JSON 里可能把令牌放在嵌套字段；深度 ≤3，防止在大对象上耗死
  const walk = (node, depth, key, location) => {
    if (depth > 3 || found.length >= 8) return;
    if (typeof node === 'string') {
      take(location, key, node);
      return;
    }
    if (!node || typeof node !== 'object') return;
    for (const child of Object.keys(node)) {
      walk(node[child], depth + 1, key + '.' + child, location);
    }
  };

  const scan = (store, location) => {
    try {
      for (let i = 0; i < store.length && found.length < 8; i += 1) {
        const key = store.key(i);
        const raw = store.getItem(key);
        if (!raw || raw.length > 200000) continue;
        take(location, key, raw);
        if (raw[0] === '{' || raw[0] === '[') {
          try { walk(JSON.parse(raw), 0, key, location); } catch (e) {}
        }
      }
    } catch (e) {}
  };

  scan(localStorage, 'localStorage');
  scan(sessionStorage, 'sessionStorage');

  try {
    for (const part of String(document.cookie || '').split(';')) {
      const index = part.indexOf('=');
      if (index > 0) take('cookie', part.slice(0, index).trim(), part.slice(index + 1));
    }
  } catch (e) {}

  return JSON.stringify(found);
})()`;

const TOKEN_PROBE_TIMEOUT = 3000;

/**
 * 在窗口里扫描 JWT。超时、页面已销毁或脚本异常一律返回空数组：
 * 探测只用于诊断，不能阻断登录流程。
 */
export async function probeToken(win: BrowserWindow): Promise<TokenProbe[]> {
  if (win.isDestroyed() || win.webContents.isDestroyed()) {
    return [];
  }
  try {
    const raw = await Promise.race([
      win.webContents.executeJavaScript(TOKEN_PROBE_SCRIPT, true),
      new Promise<null>((resolve) => setTimeout(() => resolve(null), TOKEN_PROBE_TIMEOUT)),
    ]);
    if (typeof raw !== 'string' || !raw.trim()) {
      return [];
    }
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed.filter(
      (item): item is TokenProbe =>
        Boolean(item) && typeof item.location === 'string' && typeof item.key === 'string',
    );
  } catch (error) {
    console.error('[login] 令牌探测失败：', (error as Error).message);
    return [];
  }
}
