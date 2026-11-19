"""Запуск сервера: `python -m posadka_server [--host H] [--port N]`."""
from __future__ import annotations

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(description="Сервер БД «Посадка без стресса»")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7100)
    args, _ = parser.parse_known_args()

    import uvicorn

    uvicorn.run("posadka_server.app:create_app", factory=True,
                host=args.host, port=args.port)


if __name__ == "__main__":
    main()
