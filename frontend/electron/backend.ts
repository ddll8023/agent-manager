/**
 * 后端子进程管理。
 *
 * 开发态用仓库内 venv 的解释器跑 uvicorn；打包态 spawn 随包的 PyInstaller
 * onedir 产物。两种形态都通过环境变量注入数据目录，后端不依赖工作目录。
 */
import { spawn, type ChildProcess } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

import { app } from 'electron';

const PORT = 8307;
const BASE_URL = `http://127.0.0.1:${PORT}`;

let child: ChildProcess | null = null;

export function backendBaseUrl(): string {
  return BASE_URL;
}

/** 健康检查；已有实例在跑时直接复用，避免端口冲突。 */
async function isReady(): Promise<boolean> {
  try {
    const response = await fetch(`${BASE_URL}/`, { signal: AbortSignal.timeout(1500) });
    return response.ok;
  } catch {
    return false;
  }
}

function repoRoot(): string {
  return path.resolve(__dirname, '..', '..');
}

function devPython(): string {
  const venv = path.join(repoRoot(), 'backend', '.venv');
  return process.platform === 'win32'
    ? path.join(venv, 'Scripts', 'python.exe')
    : path.join(venv, 'bin', 'python');
}

function backendEnv(dataDir: string, frontendDist: string): NodeJS.ProcessEnv {
  return {
    ...process.env,
    DATABASE_URL: `sqlite:///${path.join(dataDir, 'agent_manager.db')}`,
    SECRET_KEY_FILE: path.join(dataDir, '.secret_key'),
    FRONTEND_DIST: frontendDist,
    AGENT_MANAGER_PORT: String(PORT),
  };
}

async function waitForReady(timeoutMs: number): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await isReady()) {
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 400));
  }
  throw new Error(`后端 ${timeoutMs / 1000}s 内未就绪`);
}

/** 启动后端并等待就绪，返回前端应加载的地址。 */
export async function startBackend(dataDir: string, frontendDist: string): Promise<string> {
  if (await isReady()) {
    return BASE_URL;
  }

  if (app.isPackaged) {
    // PyInstaller 在 Windows 上产出 .exe，其余平台无扩展名；按平台取实际文件名。
    const binaryName =
      process.platform === 'win32' ? 'agent-manager-backend.exe' : 'agent-manager-backend';
    const binary = path.join(process.resourcesPath, 'backend', binaryName);
    if (!fs.existsSync(binary)) {
      throw new Error(`缺少后端可执行文件：${binary}`);
    }
    child = spawn(binary, [], {
      cwd: path.dirname(binary),
      env: backendEnv(dataDir, frontendDist),
      stdio: ['ignore', 'pipe', 'pipe'],
    });
  } else {
    const python = devPython();
    if (!fs.existsSync(python)) {
      throw new Error(`缺少后端虚拟环境：${python}`);
    }
    child = spawn(
      python,
      ['-m', 'uvicorn', 'agent_manager.main:app', '--host', '127.0.0.1', '--port', String(PORT)],
      {
        cwd: path.join(repoRoot(), 'backend'),
        env: {
          ...backendEnv(dataDir, frontendDist),
          PYTHONPATH: path.join(repoRoot(), 'backend', 'src'),
        },
        stdio: ['ignore', 'pipe', 'pipe'],
      },
    );
  }

  child.stdout?.on('data', (chunk) => console.log('[backend]', String(chunk).trim()));
  child.stderr?.on('data', (chunk) => console.error('[backend]', String(chunk).trim()));
  child.on('exit', (code) => {
    console.error(`[backend] 退出，code=${code ?? 'signal'}`);
    child = null;
  });

  await waitForReady(25000);
  return BASE_URL;
}

/** 主窗口关闭时回收后端，避免端口残留。 */
export function stopBackend(): void {
  if (child && !child.killed) {
    child.kill();
    child = null;
  }
}
