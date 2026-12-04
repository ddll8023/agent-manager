/**
 * `npm run dev:electron` 的启动器。
 *
 * 部分宿主（IDE 内嵌终端、Agent 宿主）会给子进程注入 `ELECTRON_RUN_AS_NODE=1`，
 * 此时 electron 可执行文件把入口当纯 Node 脚本执行，主进程拿不到 app 对象，
 * 首个 `app.isPackaged` 就抛 TypeError。这里显式剔除该变量后再派生 Electron，
 * 让开发态入口与 start-dev 脚本走同一套防护。
 */
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import path from 'node:path';

const requireFromHere = createRequire(__filename);
// 在 Node 中 require('electron') 返回可执行文件路径，类型声明描述的是 Electron
// 内部 API，因此需要显式断言为字符串。
const electronBinary = requireFromHere('electron') as unknown as string;

const env = { ...process.env };
delete env.ELECTRON_RUN_AS_NODE;

const child = spawn(electronBinary, ['.'], {
  // 编译产物位于 frontend/electron-dist，应用根目录是其上一级
  cwd: path.resolve(__dirname, '..'),
  env,
  stdio: 'inherit',
});

child.on('exit', (code, signal) => {
  process.exit(code ?? (signal ? 1 : 0));
});
