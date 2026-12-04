/**
 * 登录窗口的网络响应采集。
 *
 * 用 CDP（`webContents.debugger`）挂上 Network 域，收集页面自己发出的 JSON 响应，
 * 再从响应体里取身份。这是浏览器扩展抓数据的标准做法：抓真实响应，而不是事后
 * 重放请求——重放容易因缺少 header、method 或签名而静默失败。
 *
 * 采集是尽力而为：attach 失败（例如 DevTools 已打开）、命令报错、响应过大都直接跳过，
 * 绝不影响登录本身。上限放在这里而不是调用方，避免一次登录把整页数据都留在内存里。
 */
import type { BrowserWindow } from 'electron';

const MAX_RESPONSES = 24;
const MAX_BODY_LENGTH = 120_000;
const EMAIL_RE = /[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}/;

const EMAIL_KEYS = ['email', 'mail', 'useremail', 'accountemail', 'preferred_username', 'upn'];
const NAME_KEYS = ['username', 'nickname', 'displayname', 'display_name', 'loginname', 'name'];
const UID_KEYS = ['uid', 'userid', 'user_id', 'sub', 'accountid', 'account_id'];

export interface CapturedIdentity {
  email?: string;
  username?: string;
  uid?: string;
}

interface CapturedBody {
  url: string;
  body: string;
}

/** 页面请求的 JSON 响应缓存，按登录窗口实例化一个。 */
export class NetworkCapture {
  private bodies: CapturedBody[] = [];
  private attached = false;
  private owner: BrowserWindow | null = null;
  private readonly pending = new Map<string, { url: string; mime: string }>();

  start(win: BrowserWindow): void {
    if (win.isDestroyed() || win.webContents.isDestroyed()) {
      return;
    }
    this.owner = win;
    const debuggerSession = win.webContents.debugger;
    try {
      debuggerSession.attach('1.3');
      this.attached = true;
    } catch (error) {
      // DevTools 占用调试通道时 attach 会失败，此时放弃采集而不是打断登录
      console.warn('[login] 无法挂载网络采集：', (error as Error).message);
      return;
    }

    debuggerSession.on('message', (_event, method, params: Record<string, unknown>) => {
      if (method === 'Network.responseReceived') {
        const response = params.response as { url?: string; mimeType?: string } | undefined;
        const requestId = String(params.requestId ?? '');
        if (requestId && response) {
          this.pending.set(requestId, {
            url: String(response.url ?? ''),
            mime: String(response.mimeType ?? ''),
          });
        }
        return;
      }
      if (method === 'Network.loadingFinished') {
        const requestId = String(params.requestId ?? '');
        const meta = this.pending.get(requestId);
        this.pending.delete(requestId);
        if (!meta || !/json/i.test(meta.mime)) {
          return;
        }
        void this.readBody(debuggerSession, requestId, meta.url);
      }
    });

    void debuggerSession.sendCommand('Network.enable').catch(() => undefined);
  }

  private async readBody(
    debuggerSession: Electron.Debugger,
    requestId: string,
    url: string,
  ): Promise<void> {
    if (this.bodies.length >= MAX_RESPONSES) {
      return;
    }
    try {
      const result = (await debuggerSession.sendCommand('Network.getResponseBody', {
        requestId,
      })) as { body?: string; base64Encoded?: boolean };
      if (!result?.body || result.base64Encoded) {
        return;
      }
      if (result.body.length > MAX_BODY_LENGTH) {
        return;
      }
      this.bodies.push({ url, body: result.body });
    } catch {
      // 响应体可能已被回收，忽略
    }
  }

  /** 从已捕获的响应里取第一个可用身份；取不到返回 null。 */
  identity(): CapturedIdentity | null {
    for (const item of this.bodies) {
      const hints = extractFromBody(item.body);
      if (hints) {
        return hints;
      }
    }
    return null;
  }

  /**
   * 未命中时的诊断信息：每个 JSON 响应的路径与顶层键名。
   *
   * 只回传键名，不回传值：目的是确认平台到底返回了什么结构，
   * 而不是把响应内容复制到日志里。
   */
  structure(): string[] {
    const lines: string[] = [];
    for (const item of this.bodies.slice(-8)) {
      const path = safePath(item.url);
      let keys: string[] = [];
      try {
        const parsed = JSON.parse(item.body) as unknown;
        keys = topKeys(parsed);
      } catch {
        keys = ['(非 JSON)'];
      }
      lines.push(`${path} {${keys.slice(0, 8).join(', ')}}`);
    }
    return lines;
  }

  stop(): void {
    this.pending.clear();
    this.bodies = [];
    if (!this.attached) {
      this.owner = null;
      return;
    }
    this.attached = false;
    try {
      const win = this.owner;
      if (win && !win.isDestroyed() && win.webContents.debugger.isAttached()) {
        win.webContents.debugger.detach();
      }
    } catch {
      // 窗口已销毁，无需 detach
    }
    this.owner = null;
  }
}

function safePath(url: string): string {
  try {
    const parsed = new URL(url);
    return parsed.pathname;
  } catch {
    return url.slice(0, 80);
  }
}

function topKeys(node: unknown): string[] {
  if (!node || typeof node !== 'object') {
    return [];
  }
  if (Array.isArray(node)) {
    return node.length ? topKeys(node[0]) : [];
  }
  return Object.keys(node as Record<string, unknown>);
}

function extractFromBody(body: string): CapturedIdentity | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(body);
  } catch {
    parsed = null;
  }

  if (parsed && typeof parsed === 'object') {
    const email = deepString(parsed, EMAIL_KEYS, 0);
    if (email && EMAIL_RE.test(email)) {
      const hints: CapturedIdentity = { email: email.trim() };
      const name = deepString(parsed, NAME_KEYS, 0);
      if (name && !EMAIL_RE.test(name)) {
        hints.username = name.trim();
      }
      const uid = deepString(parsed, UID_KEYS, 0);
      if (uid) {
        hints.uid = uid.trim();
      }
      return hints;
    }
  }

  // 非 JSON 或结构里没有身份字段时，退回文本里的邮箱
  const matched = body.match(EMAIL_RE);
  return matched ? { email: matched[0] } : null;
}

/** 浅层递归找第一个命中键名的字符串值。 */
function deepString(node: unknown, keys: string[], depth: number): string | null {
  if (!node || typeof node !== 'object' || depth > 4) {
    return null;
  }
  if (Array.isArray(node)) {
    for (const item of node.slice(0, 5)) {
      const found = deepString(item, keys, depth + 1);
      if (found) {
        return found;
      }
    }
    return null;
  }

  const record = node as Record<string, unknown>;
  for (const key of keys) {
    const found = Object.keys(record).find((item) => item.toLowerCase() === key);
    const value = found ? record[found] : null;
    if (typeof value === 'string' && value.trim()) {
      return value.trim();
    }
  }
  for (const value of Object.values(record)) {
    if (value && typeof value === 'object') {
      const found = deepString(value, keys, depth + 1);
      if (found) {
        return found;
      }
    }
  }
  return null;
}
