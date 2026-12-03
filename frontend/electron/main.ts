/**
 * Electron 主进程入口。
 *
 * 职责：固定便携数据目录（ready 前）、启动并守护后端、开主窗口、注册登录窗口 IPC。
 * 主窗口关闭即退出整个应用（含后端），不驻留托盘。
 */
import path from 'node:path';

import { app, BrowserWindow } from 'electron';

import { applyDataDir } from './app-data';
import { startBackend, stopBackend } from './backend';
import { registerLoginIpc } from './login-window';

const dataDir = applyDataDir();

let mainWindow: BrowserWindow | null = null;

async function waitForDevServer(url: string, timeoutMs = 30000): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(1000) });
      if (response.ok) {
        return;
      }
    } catch {
      // dev server 还没起来，继续等
    }
    await new Promise((resolve) => setTimeout(resolve, 300));
  }
  throw new Error(`前端开发服务器 ${url} 未就绪`);
}

async function createWindow(): Promise<void> {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 840,
    minWidth: 1080,
    minHeight: 700,
    title: 'Agent Manager',
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });

  if (app.isPackaged) {
    const frontendDist = path.join(process.resourcesPath, 'web');
    const url = await startBackend(dataDir, frontendDist);
    await mainWindow.loadURL(url);
  } else {
    // 开发态后端仍需启动，前端由 vite 提供给 Electron 加载
    await startBackend(dataDir, '');
    const devUrl = process.env.VITE_DEV_SERVER_URL ?? 'http://127.0.0.1:5173';
    await waitForDevServer(devUrl);
    await mainWindow.loadURL(devUrl);
  }
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    mainWindow?.focus();
  });

  app.whenReady().then(async () => {
    registerLoginIpc();
    try {
      await createWindow();
    } catch (error) {
      console.error('[main] 启动失败：', (error as Error).message);
      app.quit();
    }
  });

  // 全平台统一：主窗口关闭即完整退出，不留后台进程
  app.on('window-all-closed', () => {
    stopBackend();
    app.quit();
  });

  app.on('before-quit', () => {
    stopBackend();
  });
}
