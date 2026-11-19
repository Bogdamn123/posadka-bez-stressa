"""Файлы пользователя: сохранённое состояние и состояние окна."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from posadka_core.state import STATE_VERSION_KEY

from .config import BINARY_NAME


def data_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    d = base / BINARY_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def write_json(path: Path, data: Dict[str, Any]) -> None:
    try:
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass


class StateStore:
    """Хранит состояние сессии (замена localStorage)."""

    def __init__(self, directory: Optional[Path] = None) -> None:
        self.path = (directory or data_dir()) / f"{STATE_VERSION_KEY}.json"

    def load(self) -> Optional[Dict[str, Any]]:
        return read_json(self.path)

    def save(self, data: Dict[str, Any]) -> None:
        write_json(self.path, data)
