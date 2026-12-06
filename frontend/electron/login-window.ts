/**
 * 登录窗口与授权页打开能力。
 *
 * 两种用途，由 `LoginParams.mode` 决定：
 * - `external`：开窗前清空该账号分区的 Cookie 与 localStorage，再开独立分区窗口
 *   （`persist:login-<accountId>`）轮询会话 Cookie，命中后连同身份探测结果回调
 *   `/logins/submit`。TRAE 的登录态不在 Cookie 里，完成判定额外认页面存储中的 JWT，
 *   并回传令牌与 Cookie 到期时间。登录页自身跳转导致的 `ERR_ABORTED` 不判失败，
 *   由轮询与窗口关闭兜底。
 * - `oauth`：只承载平台登录页，凭据由后端轮询换 token 得到，主进程不读 Cookie。
 *
 * 授权页优先交给系统浏览器（`shell:openExternal`）：内嵌窗口的 UA 会被平台判为
 * 非受信客户端，页面直接报登录失败。窗口被关闭或超时回调 `/logins/fail`，
 * 避免会话停在等待态。
 *
 * 身份探测只影响账号标识能否自动填上：取不到就只提交已采集到的凭据，界面显示
 * 「未识别」。
 */
import { BrowserWindow, ipcMain, session, shell, type Cookie } from 'electron';

import { backendBaseUrl } from './backend';
import { identityFromCookies, probeIdentity, probeToken, type IdentityHints } from './identity-probe';
import { NetworkCapture } from './network-capture';

const POLL_INTERVAL = 2000;
const LOGIN_TIMEOUT = 10 * 60 * 1000;

/**
 * 会话 Cookie 的判定依据。
 *
 * 之前用子串匹配 sid / token，结果被埋点键误命中：`_uetsid` 含 sid、
 * `__tea_cache_tokens_*` 含 token，登录窗口一打开就判定"已登录"并回传了一堆
 * 埋点值。这里改成「显式名单 + 排除埋点前缀 + 值长度下限」三重条件。
 */
const SESSION_COOKIE_NAMES = [
  'session',
  'sessionid',
  'session_id',
  'sid_tt',
  'sid_guard',
  'passport',
  'keycloak',
  'access_token',
  'refresh_token',
  'qodersessioncookie',
];

/** 埋点与设备指纹前缀：名字像会话，实际与登录无关。 */
const TELEMETRY_PREFIXES = [
  '_uet',
  '_clck',
  '_clsk',
  '_gcl',
  '__tea',
  'ttwid',
  'gfkadpd',
  'sensorsdata',
  'sajssdk',
  'qcloud_',
];

const MIN_SESSION_VALUE_LENGTH = 8;
const PLATFORM_DOMAINS: Record<string, string[]> = {
  WorkBuddy: ['workbuddy', 'codebuddy'],
  TRAE: ['trae'],
  'Qoder CN': ['qoder.com.cn', 'qoder.cn'],
};

export interface LoginParams {
  accountId: string;
  sessionId: string;
  platform: string;
  loginUrl: string;
  /** oauth：只加载授权页，会话由后端轮询推进；external：轮询分区 Cookie */
  mode?: 'oauth' | 'external';
}

const windows = new Map<string, BrowserWindow>();

export function registerLoginIpc(): void {
  ipcMain.handle('login:open', async (_event, params: LoginParams) => openLogin(params));
  // 授权页改用系统浏览器打开：内嵌窗口的 UA 会被平台判为非受信客户端
  ipcMain.handle('shell:openExternal', async (_event, url: string) => {
    if (typeof url !== 'string' || !url.startsWith('https://')) {
      return { ok: false, message: '授权地址不合法' };
    }
    try {
      await shell.openExternal(url);
      return { ok: true };
    } catch (error) {
      return { ok: false, message: (error as Error).message };
    }
  });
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

  // 重新登录必须从干净分区开始：persist 分区会保留上一次的会话 Cookie 与
  // localStorage（TRAE 的 Cloud-IDE-JWT 存在后者），不清掉的话首个轮询就会
  // 命中旧凭据，把过期登录态当成新登录再提交一次。
  if (params.mode !== 'oauth') {
    try {
      await accountSession.clearStorageData({ storages: ['cookies', 'localstorage'] });
    } catch (error) {
      console.warn('[login] 清理登录分区数据失败：', (error as Error).message);
    }
  }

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

  // 采集页面真实响应：身份从中取比事后重放稳
  const capture = new NetworkCapture();
  capture.start(win);

  let settled = false;
  const startedAt = Date.now();
  const isOAuth = params.mode === 'oauth';
  let polls = 0;

  // 授权模式下凭据由后端换 token 得到，窗口只负责承载登录页，不读 Cookie
  const timer = isOAuth ? null : setInterval(async () => {
    if (settled) {
      return;
    }
    if (Date.now() - startedAt > LOGIN_TIMEOUT) {
      settled = true;
      if (timer) clearInterval(timer);
      await reportFailure(params, 'expired', '登录超时，请重新发起');
      win.close();
      return;
    }
    const cookies = await accountSession.cookies.get({});
    let ready = hasSessionCookie(cookies, params.platform);
    if (!ready && params.platform === 'TRAE') {
      // TRAE 的数据面鉴权走 Cloud-IDE-JWT，登录态不在 Cookie 里；网页端把令牌
      // 写进存储时就视为登录完成。每 3 次轮询扫一遍，避免每 2 秒跑一次注入脚本。
      polls += 1;
      if (polls % 3 === 0) {
        ready = (await probeToken(win)).length > 0;
      }
    }
    if (!ready || settled) {
      return;
    }
    settled = true;
    if (timer) clearInterval(timer);
    await submitCookies(params, cookies, win, capture);
    win.close();
  }, POLL_INTERVAL);

  win.on('closed', async () => {
    if (timer) {
      clearInterval(timer);
    }
    capture.stop();
    windows.delete(params.accountId);
    if (!settled) {
      settled = true;
      await reportFailure(params, 'network', '登录窗口已关闭，未获取到会话');
    }
  });

  try {
    await win.loadURL(params.loginUrl);
  } catch (error) {
    // 页面自身的跳转会以 ERR_ABORTED 中断 loadURL，这不代表加载失败：
    // 登录是否完成由 Cookie / JWT 轮询判定，窗口被关闭时再按失败回报。
    if ((error as { code?: string }).code !== 'ERR_ABORTED') {
      if (timer) {
        clearInterval(timer);
      }
      settled = true;
      await reportFailure(params, 'network', `登录页加载失败：${(error as Error).message}`);
      win.close();
      return { ok: false, message: '登录页加载失败' };
    }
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

/** 单个 Cookie 是否为登录会话凭据：名单命中、非埋点、值长度达下限。 */
function isSessionCookie(cookie: Cookie): boolean {
  const name = cookie.name.toLowerCase();
  if (TELEMETRY_PREFIXES.some((prefix) => name.startsWith(prefix))) {
    return false;
  }
  if ((cookie.value ?? '').length < MIN_SESSION_VALUE_LENGTH) {
    return false;
  }
  return SESSION_COOKIE_NAMES.some((hint) => name === hint || name.includes(hint));
}

function hasSessionCookie(cookies: Cookie[], platform: string): boolean {
  return platformCookies(cookies, platform).some(isSessionCookie);
}

async function submitCookies(
  params: LoginParams,
  cookies: Cookie[],
  win: BrowserWindow,
  capture: NetworkCapture,
): Promise<void> {
  const scoped = platformCookies(cookies, params.platform);
  const cookieHeader = scoped.map((cookie) => `${cookie.name}=${cookie.value}`).join('; ');

  // 只有会话类 Cookie 的到期时间能代表凭据可用期：埋点与 WAF Cookie 的寿命
  // 远短于登录态（如 Qoder 的 acw_tc 只有 30 分钟），参与计算会把可用凭据
  // 误判成已过期。同一账号可能有多个会话 Cookie，取最晚到期的那个。
  // 会话级 Cookie（无 expirationDate）随窗口关闭消失，不参与。
  const persistent = scoped.filter(
    (cookie) =>
      isSessionCookie(cookie) &&
      typeof cookie.expirationDate === 'number' &&
      cookie.expirationDate > 0,
  );
  const cookieExpiresAt = persistent.length
    ? new Date(Math.max(...persistent.map((cookie) => cookie.expirationDate as number)) * 1000).toISOString()
    : undefined;

  // 优先级：页面真实响应（CDP）→ Cookie 里的 JWT → 页面内探测
  let identity: IdentityHints | null = capture.identity();
  if (!identity?.email) {
    identity = mergeIdentity(identity, identityFromCookies(scoped));
  }
  let endpoints: string[] = [];
  if (!identity?.email) {
    // cookie 命中时页面往往还在跳转，留一点渲染时间再读 DOM / storage
    await new Promise((resolve) => setTimeout(resolve, 1200));
    const probe = await probeIdentity(win);
    identity = mergeIdentity(identity, probe.hints);
    endpoints = probe.endpoints;
  }
  console.log('[login] 身份候选：', identity ? Object.keys(identity).join(',') : '未命中');

  // TRAE：访问令牌只存在于页面存储（Cloud-IDE-JWT），不能靠 Cookie 拿到。
  // 命中即连同元信息一起回传：元信息进日志，令牌交给后端落库。
  const tokenNotes: string[] = [];
  let accessToken: string | undefined;
  let accessTokenExpiresAt: string | undefined;
  if (params.platform === 'TRAE') {
    const probes = await probeToken(win);
    const primary = probes[0];
    if (primary) {
      accessToken = primary.token;
      accessTokenExpiresAt = primary.expiresAt;
      for (const probe of probes.slice(0, 3)) {
        tokenNotes.push(
          `token-probe: ${probe.location}:${probe.key} len=${probe.length} prefix=${probe.prefix}` +
            (probe.expiresAt ? ` exp=${probe.expiresAt}` : ''),
        );
      }
      console.log('[login] TRAE 令牌命中：\n' + tokenNotes.join('\n'));
    } else {
      tokenNotes.push('token-probe: 未命中（存储与 cookie 中均无 JWT）');
      console.log('[login] TRAE 令牌未命中');
    }
  }

  // 未命中身份时回传响应结构与页面接口，便于判断平台到底有没有可读身份
  const diagnostics = [
    ...tokenNotes,
    ...(identity ? [] : [...capture.structure(), ...endpoints]),
  ].slice(-8);

  await post('/api/v1/logins/submit', {
    session_id: params.sessionId,
    cookie: cookieHeader,
    identity: identity ?? undefined,
    access_token: accessToken,
    access_token_expires_at: accessTokenExpiresAt,
    cookie_expires_at: cookieExpiresAt,
    diagnostics: diagnostics.length ? diagnostics : undefined,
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
