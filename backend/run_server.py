"""PyInstaller 打包入口：以固定端口启动 FastAPI，供 Electron 主进程 spawn。"""
import os

import uvicorn

from agent_manager.main import app


def main() -> None:
    port = int(os.environ.get("AGENT_MANAGER_PORT", "8307"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")


if __name__ == "__main__":
    main()
