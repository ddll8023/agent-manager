/** preload 暴露的桌面能力；在浏览器中直接访问时为 undefined。 */
export interface LoginWindowParams {
  accountId: string;
  sessionId: string;
  platform: string;
  loginUrl: string;
  /** oauth：只打开授权页，不轮询 Cookie；external：轮询分区 Cookie */
  mode?: 'oauth' | 'external';
}

export interface DesktopApi {
  openLogin(params: LoginWindowParams): Promise<{ ok: boolean; message?: string }>;
  closeLogin(accountId: string): Promise<void>;
  /** 用系统浏览器打开授权页；内嵌窗口的 UA 会被平台拒绝 */
  openExternal(url: string): Promise<{ ok: boolean; message?: string }>;
}

declare global {
  interface Window {
    desktop?: DesktopApi;
  }
}

export {};
