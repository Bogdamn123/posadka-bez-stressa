"""Состояние приложения и его (де)сериализация."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .data import START_CLOCK

STATE_VERSION_KEY = "posadka-bez-stressa-v1"  # имя ключа/файла как в оригинале


@dataclass
class Breath:
    mode: str  # "breath" | "words"
    left: int
    text: str
    t: int = 0


@dataclass
class State:
    screen: str = "start"
    hist: List[str] = field(default_factory=list)
    ticket: bool = False
    booking: str = ""
    flight: Dict[str, Any] = field(default_factory=dict)
    pace: Optional[str] = None
    size: int = 1
    contrast: int = 0
    speak: bool = False
    clock: int = START_CLOCK
    step: int = 0
    road: int = 0
    map_floor: int = 0
    vol: bool = False
    buddy: bool = False
    buddy_data: Dict[str, Any] = field(default_factory=dict)
    breath: Optional[Breath] = None  # не сохраняется

    PERSISTED = ("screen", "hist", "ticket", "booking", "flight", "pace", "size",
                 "contrast", "speak", "clock", "step", "road", "map_floor", "vol", "buddy", "buddy_data")

    def to_dict(self) -> Dict[str, Any]:
        return {k: getattr(self, k) for k in self.PERSISTED}

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "State":
        s = cls()
        if isinstance(data, dict):
            for k in cls.PERSISTED:
                if k in data:
                    setattr(s, k, data[k])
        return s

    def boot(self) -> None:
        """Правила первого экрана при запуске."""
        if not self.ticket:
            self.screen = "start"
        elif not self.pace:
            self.screen = "pace"
        elif self.screen in ("start", "pace"):
            self.screen = "flight"
        if self.contrast != 0:
            self.contrast = 2
        if not isinstance(self.hist, list):
            self.hist = []
        if not isinstance(self.flight, dict):
            self.flight = {}
        if not isinstance(self.booking, str):
            self.booking = ""
        if not isinstance(self.buddy_data, dict):
            self.buddy_data = {}
