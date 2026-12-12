"""Состояние приложения и его (де)сериализация."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .data import FLIGHT, LAST_STEP, START_CLOCK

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
    route_start: str = ""
    map_floor: int = 0
    vol: bool = False
    help_request: Dict[str, Any] = field(default_factory=dict)
    buddy: bool = False
    buddy_data: Dict[str, Any] = field(default_factory=dict)
    breath: Optional[Breath] = None  # не сохраняется

    PERSISTED = ("screen", "hist", "ticket", "booking", "flight", "pace", "size",
                 "contrast", "speak", "clock", "step", "road", "route_start", "map_floor", "vol",
                 "help_request", "buddy", "buddy_data")

    def to_dict(self) -> Dict[str, Any]:
        return {k: getattr(self, k) for k in self.PERSISTED}

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "State":
        s = cls()
        if isinstance(data, dict):
            for k in cls.PERSISTED:
                if k in data:
                    setattr(s, k, data[k])
            if "route_start" not in data and isinstance(s.road, int) and s.road > 0:
                legacy_nodes = ("cafe_1", "board_1", "lift_1", "lift_2")
                if s.step == LAST_STEP and isinstance(s.flight, dict):
                    s.route_start = f"gate_{s.flight.get('gate', FLIGHT.gate)}"
                else:
                    s.route_start = legacy_nodes[min(s.road, len(legacy_nodes) - 1)]
                s.road = 0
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
        if not isinstance(self.route_start, str):
            self.route_start = ""
        if not isinstance(self.buddy_data, dict):
            self.buddy_data = {}
        if not isinstance(self.help_request, dict):
            self.help_request = {}
