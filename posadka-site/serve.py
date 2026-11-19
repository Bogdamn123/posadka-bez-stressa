"""Локальный запуск сайта вместе с API и базой данных.

    python serve.py [--host H] [--port N]     # по умолчанию 127.0.0.1:7100

Сервер берётся из соседнего пакета `posadka-server` (если он не установлен
через pip, исходники подхватываются из ../posadka-server/src).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERVER_SRC = ROOT.parent / "posadka-server" / "src"
if SERVER_SRC.is_dir() and str(SERVER_SRC) not in sys.path:
    sys.path.insert(0, str(SERVER_SRC))

CORE_SRC = ROOT.parent / "posadka-core" / "src"
if CORE_SRC.is_dir() and str(CORE_SRC) not in sys.path:
    sys.path.insert(0, str(CORE_SRC))


def main() -> None:
    from posadka_server.__main__ import main as server_main

    server_main()


if __name__ == "__main__":
    main()
