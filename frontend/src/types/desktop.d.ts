/** preload 暴露的桌面能力；在浏览器中直接访问时为 undefined。 */
export interface LoginWindowParams {
  accountId: string;
  sessionId: string;
  platform: string;
  loginUrl: string;
}

export interface DesktopApi {
  openLogin(params: LoginWindowParams): Promise<{ ok: boolean; message?: string }>;
  closeLogin(accountId: string): Promise<void>;
}

declare global {
  interface Window {
    desktop?: DesktopApi;
  }
}

export {};
