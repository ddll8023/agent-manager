#!/usr/bin/env bash
#
# 开发态一键启动：先起 Vite（5173），就绪后启动 Electron。
# 后端由 Electron 主进程负责启动与回收，脚本只守护 Vite。
# 缺依赖只提示、不自动安装；退出时回收 Vite，避免端口残留。
# macOS 可双击运行（.command 由终端打开），也可在终端直接执行。

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND_DIR="$ROOT_DIR/frontend"
FRONTEND_PORT=5173
READY_TIMEOUT=30
VITE_PID=""

info() { printf '%s\n' "$*"; }
fail() { printf '错误：%s\n' "$*" >&2; exit 1; }

cleanup() {
  if [[ -n "$VITE_PID" ]] && kill -0 "$VITE_PID" 2>/dev/null; then
    kill "$VITE_PID" 2>/dev/null || true
    wait "$VITE_PID" 2>/dev/null || true
    info "已停止 Vite（pid $VITE_PID）"
  fi
}
trap cleanup EXIT INT TERM

# ---- 工具守卫 ----
for tool in node npm; do
  command -v "$tool" >/dev/null 2>&1 || fail "未找到 $tool，请先安装后再运行"
done

# ---- 依赖守卫：只提示，不自动安装 ----
[[ -d "$FRONTEND_DIR/node_modules" ]] \
  || fail "缺少 frontend/node_modules，请执行：cd frontend && npm install"
[[ -d "$ROOT_DIR/backend/.venv" ]] \
  || fail "缺少 backend/.venv，请执行：cd backend && uv sync"
[[ -d "$FRONTEND_DIR/node_modules/electron/dist" ]] \
  || fail "缺少 Electron 运行时，请执行：cd frontend && npm install"

# ---- 端口守卫 ----
holder="$(lsof -nP -iTCP:"$FRONTEND_PORT" -sTCP:LISTEN -t 2>/dev/null | head -1 || true)"
[[ -z "$holder" ]] || fail "端口 $FRONTEND_PORT 已被占用（pid $holder），请先停止占用进程"

# ---- Vite ----
info "启动前端开发服务器 http://127.0.0.1:$FRONTEND_PORT"
(
  cd "$FRONTEND_DIR" || exit 1
  exec npm run dev
) &
VITE_PID=$!

# 关闭主窗口或异常退出时回收 Vite；npm 未把信号传给子进程时按端口兜底
cleanup_vite() {
  kill "$VITE_PID" 2>/dev/null || true
  holder="$(lsof -nP -iTCP:"$FRONTEND_PORT" -sTCP:LISTEN -t 2>/dev/null | head -1 || true)"
  [[ -z "$holder" ]] || kill "$holder" 2>/dev/null || true
}
trap cleanup_vite EXIT

ready=0
for _ in $(seq 1 "$READY_TIMEOUT"); do
  if curl -sf "http://127.0.0.1:$FRONTEND_PORT/" >/dev/null 2>&1; then
    ready=1
    break
  fi
  kill -0 "$VITE_PID" 2>/dev/null || fail "Vite 进程已退出，请检查上面的启动日志"
  sleep 1
done
[[ "$ready" -eq 1 ]] || fail "Vite ${READY_TIMEOUT}s 内未就绪"

# ---- Electron ----
info "编译主进程并启动应用；关闭主窗口即退出（后端一并回收）"
cd "$FRONTEND_DIR"
npm run build:electron
# 某些宿主会注入该变量，导致 Electron 以纯 Node 模式运行、拿不到 app 对象
unset ELECTRON_RUN_AS_NODE
npx electron .
