#!/usr/bin/env node
/**
 * 便携包出包入口。
 *
 * 规则：只出免安装 zip；锁定本机平台与架构，架构不符直接失败；macOS 用 ad-hoc
 * 签名；出包前断言后端 onedir、前端 dist、主进程编译产物齐全，缺一不出包。
 * 清理只删上次的构建产物，release/data 等便携数据原位保留。
 */
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const frontendDir = path.join(root, 'frontend');
const releaseDir = path.join(frontendDir, 'release');

const requiredArtifacts = [
  [path.join(frontendDir, 'electron-dist', 'main.js'), '先执行 npm run build:electron'],
  [path.join(frontendDir, 'dist', 'index.html'), '先执行 npm run build:web'],
  [
    path.join(root, 'backend', 'dist', 'agent-manager-backend', 'agent-manager-backend'),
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

// 只清理上次构建产物，保留 release/data 等便携数据
if (fs.existsSync(releaseDir)) {
  for (const name of fs.readdirSync(releaseDir)) {
    const isBuildOutput =
      /-(unpacked|arm64|x64|universal)$/.test(name) ||
      name.endsWith('.zip') ||
      name.endsWith('.blockmap') ||
      name.startsWith('builder-');
    if (isBuildOutput) {
      fs.rmSync(path.join(releaseDir, name), { recursive: true, force: true });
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
execFileSync('npx', args, {
  cwd: frontendDir,
  stdio: 'inherit',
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
