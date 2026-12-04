#!/usr/bin/env node
/**
 * 便携包出包入口。
 *
 * 规则：只出免安装 zip；锁定本机平台与架构，架构不符直接失败；macOS 用 ad-hoc
 * 签名；出包前断言后端 onedir、前端 dist、主进程编译产物齐全，缺一不出包。
 * 清理只删上次的 zip / blockmap / builder-* 文件；win-unpacked 等目录交给
 * electron-builder 重建，release/data 原位保留。
 */
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const frontendDir = path.join(root, 'frontend');
const releaseDir = path.join(frontendDir, 'release');

// PyInstaller 在 Windows 上产出 .exe，其余平台无扩展名
const backendBinaryName = process.platform === 'win32' ? 'agent-manager-backend.exe' : 'agent-manager-backend';

const requiredArtifacts = [
  [path.join(frontendDir, 'electron-dist', 'main.js'), '先执行 npm run build:electron'],
  [path.join(frontendDir, 'dist', 'index.html'), '先执行 npm run build:web'],
  [
    path.join(root, 'backend', 'dist', 'agent-manager-backend', backendBinaryName),
    '先执行后端打包：cd backend && uv run pyinstaller agent_manager_backend.spec',
  ],
];

function fail(message) {
  console.error(`\n[package] ${message}\n`);
  process.exit(1);
}

for (const [target, hint] of requiredArtifacts) {
  if (!fs.existsSync(target)) {
    fail(`缺少产物 ${target}\n          ${hint}`);
  }
}

const platform = process.platform;
const arch = os.arch();
if (!['darwin', 'win32'].includes(platform)) {
  fail(`只支持 macOS 与 Windows 出包，当前 ${platform}`);
}
if (!['arm64', 'x64'].includes(arch)) {
  fail(`不支持的架构 ${arch}`);
}

// 只清理上次的构建文件。目录（win-unpacked 等）交给 electron-builder 重建：
// 一次删掉数百个文件会触发宿主/系统的批量删除保护，也不符合可恢复删除的约定。
if (fs.existsSync(releaseDir)) {
  for (const name of fs.readdirSync(releaseDir)) {
    const target = path.join(releaseDir, name);
    const isBuildFile =
      fs.statSync(target).isFile() &&
      (name.endsWith('.zip') || name.endsWith('.blockmap') || name.startsWith('builder-'));
    if (isBuildFile) {
      fs.unlinkSync(target);
    }
  }
}

const args = ['electron-builder'];
if (platform === 'darwin') {
  args.push('--mac', 'zip', `--${arch}`);
}
if (platform === 'win32') {
  args.push('--win', 'zip', '--x64');
}
// 不发布到远端；签名身份由 electron-builder 配置里的 "-" 决定（ad-hoc）
args.push('--publish', 'never');

console.log(`[package] ${platform}-${arch}，开始出包…`);
// Windows 上 npx 是 .cmd，execFile 无法直接执行，需要走 shell 解析
execFileSync(platform === 'win32' ? 'npx.cmd' : 'npx', args, {
  cwd: frontendDir,
  stdio: 'inherit',
  shell: platform === 'win32',
  env: { ...process.env, CSC_IDENTITY_AUTO_DISCOVERY: 'false' },
});

const bundles = fs.existsSync(releaseDir)
  ? fs.readdirSync(releaseDir).filter((name) => name.endsWith('.zip'))
  : [];
if (!bundles.length) {
  fail('出包结束但未找到 zip，检查 electron-builder 输出');
}

console.log('\n[package] 完成：');
for (const name of bundles) {
  const file = path.join(releaseDir, name);
  const size = (fs.statSync(file).size / 1024 / 1024).toFixed(1);
  console.log(`  ${file}  (${size} MB)`);
}
console.log('  首次运行会在程序目录旁创建 data/，数据库、密钥与日志都在其中。\n');
