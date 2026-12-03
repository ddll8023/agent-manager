#!/usr/bin/env bash
#
# macOS 双击出包：先构建前端与主进程，再把后端打成 onedir，最后出便携 zip。
# 任一步失败即停，不产出半成品。

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

info() { printf '%s\n' "$*"; }
fail() { printf '错误：%s\n' "$*" >&2; exit 1; }

for tool in node npm uv; do
  command -v "$tool" >/dev/null 2>&1 || fail "未找到 $tool，请先安装后再运行"
done

[[ -d "$ROOT_DIR/frontend/node_modules" ]] \
  || fail "缺少 frontend/node_modules，请执行：cd frontend && npm install"
[[ -d "$ROOT_DIR/backend/.venv" ]] \
  || fail "缺少 backend/.venv，请执行：cd backend && uv sync"

info "==> 构建前端与主进程"
cd "$ROOT_DIR/frontend"
npm run build

info "==> 打包后端（PyInstaller onedir）"
cd "$ROOT_DIR/backend"
uv run pyinstaller --noconfirm --clean agent_manager_backend.spec

info "==> 出便携 zip"
cd "$ROOT_DIR"
node scripts/package-portable.mjs

info "完成。产物在 frontend/release/ 下。"
