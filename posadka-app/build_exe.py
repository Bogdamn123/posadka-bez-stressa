"""Сборка одного PosadkaBezStressa.exe (PyInstaller).

    pip install -e ../posadka-core -e ../posadka-ui -e .[build]
    python build_exe.py
"""
from pathlib import Path

import PyInstaller.__main__
from PIL import Image

HERE = Path(__file__).parent
png = HERE / "src" / "posadka_app" / "assets" / "appIcon.png"
ico = HERE / "build" / "appIcon.ico"
ico.parent.mkdir(exist_ok=True)
Image.open(png).save(ico, sizes=[(256, 256), (64, 64), (48, 48), (32, 32), (16, 16)])

PyInstaller.__main__.run([
    str(HERE / "src" / "posadka_app" / "__main__.py"),
    "--name", "PosadkaBezStressa",
    "--onefile", "--windowed",
    "--icon", str(ico),
    "--paths", str(HERE / "src"),
    "--collect-data", "posadka_ui",
    "--add-data", f"{png.parent}{';' if __import__('os').name == 'nt' else ':'}posadka_app/assets",
    "--collect-submodules", "webview",
    "--noconfirm",
])
