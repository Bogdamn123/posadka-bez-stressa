"""Запоминание размера/положения окна (формат как в window_state.config.json)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from .config import DEFAULT_HEIGHT, DEFAULT_WIDTH, MIN_HEIGHT, MIN_WIDTH
from .storage import data_dir, read_json, write_json


@dataclass
class WindowState:
    width: int = DEFAULT_WIDTH
    height: int = DEFAULT_HEIGHT
    x: Optional[int] = None
    y: Optional[int] = None
    maximize: bool = False
    resizable: bool = True
    minWidth: int = MIN_WIDTH
    minHeight: int = MIN_HEIGHT
    maxWidth: int = -1
    maxHeight: int = -1

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "WindowState":
        w = cls()
        if data:
            for k in asdict(w):
                if k in data:
                    setattr(w, k, data[k])
        return w


class WindowStateStore:
    def __init__(self, directory: Optional[Path] = None) -> None:
        self.path = (directory or data_dir()) / "window_state.config.json"

    def load(self) -> WindowState:
        return WindowState.from_dict(read_json(self.path))

    def save(self, ws: WindowState) -> None:
        write_json(self.path, asdict(ws))
