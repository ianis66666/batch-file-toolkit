# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec file for Batch File Toolkit (Windows single-file builds).

Builds two standalone single-file executables into dist/:
  1. BatchFileToolkit.exe      — Desktop tkinter GUI (console=False)
  2. BatchFileToolkit-CLI.exe  — Command-line interface (console=True)

Run on Windows with:
    pyinstaller --clean --noconfirm batch-file-toolkit.spec
"""

from PyInstaller.utils.hooks import collect_submodules

pil_hiddenimports = collect_submodules("PIL")
tk_hiddenimports = [
    "tkinter",
    "tkinter.ttk",
    "tkinter.filedialog",
    "tkinter.messagebox",
    "tkinter.scrolledtext",
]

shared_datas = [
    ("classify_config.json", "."),
]

# ---------------------------------------------------------------------------
# 1. GUI Executable (windowed, no console)
# ---------------------------------------------------------------------------
a_gui = Analysis(
    ["app.py"],
    pathex=[],
    binaries=[],
    datas=shared_datas,
    hiddenimports=tk_hiddenimports + pil_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz_gui = PYZ(a_gui.pure)

exe_gui = EXE(
    pyz_gui,
    a_gui.scripts,
    a_gui.binaries,
    a_gui.datas,
    [],
    name="BatchFileToolkit",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

# ---------------------------------------------------------------------------
# 2. CLI Executable (console enabled for cmd / PowerShell automation)
# ---------------------------------------------------------------------------
a_cli = Analysis(
    ["cli.py"],
    pathex=[],
    binaries=[],
    datas=shared_datas,
    hiddenimports=pil_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter"],
    noarchive=False,
)

pyz_cli = PYZ(a_cli.pure)

exe_cli = EXE(
    pyz_cli,
    a_cli.scripts,
    a_cli.binaries,
    a_cli.datas,
    [],
    name="BatchFileToolkit-CLI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
