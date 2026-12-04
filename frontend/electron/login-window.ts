/**
 * 登录窗口。
 *
 * 每个账号一个持久化分区（`persist:login-<accountId>`），登录态互不覆盖。
 * 窗口由外壳打开，主进程直接读自己的 session cookie，不需要浏览器自动化。
 *
 * 命中会话 Cookie 后回调后端 `/logins/submit`；窗口被关闭或超时则回调
 * `/logins/fail`，避免会话停在等待态。
 *
 * 提交前会在窗口内做一次身份探测，把可读的邮箱 / 用户名一并送过去，
 * 让账号标识不必手填；探测不到就只提交 Cookie，由界面降级为「待登录确认」。
 */
import { BrowserWindow, ipcMain, session, type Cookie } from 'electron';

import { backendBaseUrl } from './backend';
import { identityFromCookies, probeIdentity, type IdentityHints } from './identity-probe';

const POLL_INTERVAL = 2000;
const LOGIN_TIMEOUT = 10 * 60 * 1000;

/** 会话 Cookie 的名称特征与各平台的域名特征。 */
const SESSION_HINTS = ['keycloak', 'session', 'sid', 'token'];
const PLATFORM_DOMAINS: Record<string, string[]> = {
  WorkBuddy: ['workbuddy', 'codebuddy'],
  TRAE: ['trae'],
};

export interface LoginParams {
  accountId: string;
  sessionId: string;
  platform: string;
  loginUrl: string;
}

const windows = new Map<string, BrowserWindow>();

export function registerLoginIpc(): void {
  ipcMain.handle('login:open', async (_event, params: LoginParams) => openLogin(params));
  ipcMain.handle('login:close', async (_event, accountId: string) => {
    const win = windows.get(accountId);
    if (!win) {
      return;
    }
    try {
      if (!win.isDestroyed()) {
        win.close();
      }
    } catch (error) {
      console.warn('[login] 关闭登录窗口失败：', (error as Error).message);
    }
    windows.delete(accountId);
  });
}

async function openLogin(params: LoginParams): Promise<{ ok: boolean; message?: string }> {
  // 复用已开窗口前必须防御：窗口被销毁后连 isDestroyed() 都可能抛
  // "Object has been destroyed"（V8 包装已失效），异常直接冒到渲染层会打断登录。
  const existing = windows.get(params.accountId);
  if (existing) {
    try {
      if (!existing.isDestroyed()) {
        existing.focus();
        return { ok: true, message: '登录窗口已打开' };
      }
    } catch (error) {
      console.warn('[login] 复用的登录窗口已失效：', (error as Error).message);
    }
    windows.delete(params.accountId);
  }

  const partition = `persist:login-${params.accountId}`;
  const accountSession = session.fromPartition(partition);

  const win = new BrowserWindow({
    width: 480,
    height: 760,
    title: `登录 ${params.platform}`,
    autoHideMenuBar: true,
    webPreferences: {
      partition,
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });
  windows.set(params.accountId, win);

  let settled = false;
  const startedAt = Date.now();

  const timer = setInterval(async () => {
    if (settled) {
      return;
    }
    if (Date.now() - startedAt > LOGIN_TIMEOUT) {
      settled = true;
      clearInterval(timer);
      await reportFailure(params, 'expired', '登录超时，请重新发起');
      win.close();
      return;
    }
    const cookies = await accountSession.cookies.get({});
    if (!hasSessionCookie(cookies, params.platform)) {
      return;
    }
    settled = true;
    clearInterval(timer);
    await submitCookies(params, cookies, win);
    win.close();
  }, POLL_INTERVAL);

  win.on('closed', async () => {
    clearInterval(timer);
    windows.delete(params.accountId);
    if (!settled) {
      settled = true;
      await reportFailure(params, 'network', '登录窗口已关闭，未获取到会话');
    }
  });

  try {
    await win.loadURL(params.loginUrl);
  } catch (error) {
    clearInterval(timer);
    settled = true;
    await reportFailure(params, 'network', `登录页加载失败：${(error as Error).message}`);
    win.close();
    return { ok: false, message: '登录页加载失败' };
  }
  return { ok: true };
}

function platformCookies(cookies: Cookie[], platform: string): Cookie[] {
  const domains = PLATFORM_DOMAINS[platform] ?? [];
  if (!domains.length) {
    return cookies;
  }
  return cookies.filter((cookie) => domains.some((domain) => (cookie.domain ?? '').includes(domain)));
}

function hasSessionCookie(cookies: Cookie[], platform: string): boolean {
  return platformCookies(cookies, platform).some((cookie) =>
    SESSION_HINTS.some((hint) => cookie.name.toLowerCase().includes(hint)),
  );
}

async function submitCookies(
  params: LoginParams,
  cookies: Cookie[],
  win: BrowserWindow,
): Promise<void> {
  const scoped = platformCookies(cookies, params.platform);
  const cookieHeader = scoped.map((cookie) => `${cookie.name}=${cookie.value}`).join('; ');

  // 先读 Cookie 里的 JWT（同步、最稳）；拿不到邮箱再进页面探测补
  let identity = identityFromCookies(scoped);
  let endpoints: string[] = [];
  if (!identity?.email) {
    // cookie 命中时页面往往还在跳转，留一点渲染时间再读 DOM / storage
    await new Promise((resolve) => setTimeout(resolve, 1200));
    const probe = await probeIdentity(win);
    identity = mergeIdentity(identity, probe.hints);
    endpoints = probe.endpoints;
  }
  console.log('[login] 身份候选：', identity ? Object.keys(identity).join(',') : '未命中');

  await post('/api/v1/logins/submit', {
    session_id: params.sessionId,
    cookie: cookieHeader,
    identity: identity ?? undefined,
    // 未命中身份时把页面接口一并回传，便于判断该抓哪个接口，避免反复试错
    page_endpoints: identity ? undefined : endpoints.slice(-8),
  });
}

/** 合并两个来源的候选，前者优先；两边都空时返回 null。 */
function mergeIdentity(
  primary: IdentityHints | null,
  secondary: IdentityHints | null,
): IdentityHints | null {
  if (!primary && !secondary) {
    return null;
  }
  return {
    email: primary?.email ?? secondary?.email,
    username: primary?.username ?? secondary?.username,
    uid: primary?.uid ?? secondary?.uid,
  };
}

async function reportFailure(
  params: LoginParams,
  reason: 'expired' | 'risk_blocked' | 'credential_invalid' | 'network',
  message: string,
): Promise<void> {
  await post('/api/v1/logins/fail', { session_id: params.sessionId, reason, message });
}

async function post(pathname: string, body: unknown): Promise<void> {
  try {
    await fetch(`${backendBaseUrl()}${pathname}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch (error) {
    console.error(`[login] 回调 ${pathname} 失败：`, (error as Error).message);
  }
}
