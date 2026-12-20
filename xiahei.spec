# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：把 Python 运行时、依赖包和语音模型一起打进发行目录。"""

import os

from PyInstaller.utils.hooks import collect_all

datas = []
binaries = []
hiddenimports = []

for pkg in ("vosk", "sounddevice", "comtypes"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

hiddenimports += [
    "pyttsx3",
    "pyttsx3.drivers",
    "pyttsx3.drivers.sapi5",
    "win32com",
    "win32com.client",
    "app",
    "app.avatar",
    "app.config",
    "app.dialogs",
    "app.intent",
    "app.llm",
    "app.logging_setup",
    "app.speech",
    "app.tray",
    "app.window",
]

datas += [("models/vosk-model-small-cn-0.22", "models/vosk-model-small-cn-0.22")]

icon_path = os.path.join("build", "xiaohei.ico")
icon = icon_path if os.path.exists(icon_path) else None

a = Analysis(
    ["main.py"],
    pathex=[os.path.abspath(".")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc_data", "test"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="XiaoHei",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=icon,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="XiaoHei",
)
