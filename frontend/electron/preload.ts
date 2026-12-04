/** preload：只暴露登录窗口相关的最小接口，渲染进程不接触 Node。 */
import { contextBridge, ipcRenderer } from 'electron';

contextBridge.exposeInMainWorld('desktop', {
  openLogin: (params: {
    accountId: string;
    sessionId: string;
    platform: string;
    loginUrl: string;
    mode?: 'oauth' | 'external';
  }) => ipcRenderer.invoke('login:open', params),
  closeLogin: (accountId: string) => ipcRenderer.invoke('login:close', accountId),
  openExternal: (url: string) => ipcRenderer.invoke('shell:openExternal', url),
});
