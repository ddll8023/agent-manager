# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 配置：onedir 形态，随 Electron 一起分发。

onedir 而非 onefile：onefile 每次启动都要自解压，后端就绪会从约 1 秒拖到十几秒。
uvicorn 的协议与循环实现是动态导入的，必须整包收集，否则运行时找不到。
"""
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = collect_submodules("uvicorn") + collect_submodules("agent_manager")

a = Analysis(
    ["run_server.py"],
    pathex=["src"],
    binaries=[],
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="agent-manager-backend",
    debug=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="agent-manager-backend",
)
