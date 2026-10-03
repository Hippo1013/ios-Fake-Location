# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

hiddenimports = [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
]

a = Analysis(
    ["desktop_app.py"],
    pathex=[],
    binaries=[],
    datas=[
        ("desktop_runner.py", "."),
        ("main.py", "."),
        ("run.py", "."),
        ("config.py", "."),
        ("driver/*.py", "driver"),
        ("init/*.py", "init"),
        ("util/*.py", "util"),
        ("assets/app_icon.icns", "assets"),
        ("assets/app_icon.png", "assets"),
        ("assets/map", "assets/map"),
        ("*_route.txt", "."),
        ("config.yaml", "."),
        ("requirements.txt", "."),
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FakeLocation",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="FakeLocation",
)

app = BUNDLE(
    coll,
    name="FakeLocation.app",
    icon="assets/app_icon.icns",
    bundle_identifier="com.hippo.fakelocation",
    info_plist={
        "NSHighResolutionCapable": "True",
    },
)
