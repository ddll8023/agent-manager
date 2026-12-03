/**
 * 便携数据目录。
 *
 * 开发态落在仓库根 `.dev-data/`（已 gitignore），打包态落在程序目录旁的 `data/`
 * （macOS 为 .app 同级）。目录不可写时回退系统默认位置，保证应用仍能启动。
 *
 * 必须在 app ready 之前调用：userData / sessionData 一旦初始化就无法改。
 */
import fs from 'node:fs';
import path from 'node:path';

import { app } from 'electron';

/** 开发态：frontend/electron-dist → 仓库根。 */
function devDataDir(): string {
  return path.resolve(__dirname, '..', '..', '.dev-data');
}

/** 打包态：macOS exe 位于 X.app/Contents/MacOS，向上三级即 .app 同级目录。 */
function packagedDataDir(): string {
  const exeDir = path.dirname(app.getPath('exe'));
  const base = process.platform === 'darwin' ? path.resolve(exeDir, '..', '..', '..') : exeDir;
  return path.join(base, 'data');
}

/** 返回可用（存在且可写）的数据目录；打包态不可写时回退系统默认位置。 */
export function resolveDataDir(): string {
  const target = app.isPackaged ? packagedDataDir() : devDataDir();
  try {
    fs.mkdirSync(target, { recursive: true });
    fs.accessSync(target, fs.constants.W_OK);
    return target;
  } catch {
    return app.getPath('userData');
  }
}

/** 把 Electron 自身的缓存与会话目录也收进便携数据目录，ready 前调用。 */
export function applyDataDir(): string {
  const dataDir = resolveDataDir();
  const fallback = app.getPath('userData');
  if (dataDir !== fallback) {
    app.setPath('userData', path.join(dataDir, 'electron'));
    app.setPath('sessionData', path.join(dataDir, 'electron'));
  }
  return dataDir;
}
