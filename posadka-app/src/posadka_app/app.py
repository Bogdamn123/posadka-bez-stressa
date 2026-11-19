"""Создание окна и запуск."""
from __future__ import annotations

import sys
from pathlib import Path

from posadka_core import Session, State
from posadka_ui import static_dir

from .api import Api
from .config import APP_NAME
from .storage import StateStore
from .sync import SessionSync
from .window_state import WindowStateStore


def build_session(store: StateStore) -> Session:
    return Session(State.from_dict(store.load()))


def run() -> None:
    import webview  # импорт здесь, чтобы тесты шли без GUI-библиотеки

    store = StateStore()
    ws_store = WindowStateStore()
    ws = ws_store.load()
    sync = SessionSync.for_store(store.path)
    api = Api(build_session(store), store, sync)

    window = webview.create_window(
        APP_NAME,
        url=str(static_dir() / "index.html"),
        js_api=api,
        width=ws.width, height=ws.height, x=ws.x, y=ws.y,
        min_size=(ws.minWidth, ws.minHeight),
        resizable=ws.resizable,
        maximized=ws.maximize,
        text_select=True,
    )

    def on_resized(width, height):
        if not ws.maximize:
            ws.width, ws.height = width, height

    def on_moved(x, y):
        if not ws.maximize:
            ws.x, ws.y = x, y

    def on_maximized():
        ws.maximize = True

    def on_restored():
        ws.maximize = False

    def on_closing():
        ws_store.save(ws)

    window.events.resized += on_resized
    window.events.moved += on_moved
    window.events.maximized += on_maximized
    window.events.restored += on_restored
    window.events.closing += on_closing

    # На Windows pywebview принимает только .ico, на Linux/macOS — .png
    name = "appIcon.ico" if sys.platform == "win32" else "appIcon.png"
    icon = Path(__file__).parent / "assets" / name
    webview.start(icon=str(icon) if icon.is_file() else None)
