"""Расчёты: форматирование времени, длительность пути, статус."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .data import FLIGHT, WAIT_STEP, Flight
from .state import State
from .terminal import TERMINAL, build_route


def fmt(m: int) -> str:
    """Минуты от полуночи -> «Ч:ММ»."""
    m = ((m % 1440) + 1440) % 1440
    h, mm = divmod(m, 60)
    return f"{h}:{mm:02d}"


def min_word(n: int) -> str:
    a = abs(n) % 100
    b = a % 10
    if 10 < a < 20:
        return "минут"
    if b == 1:
        return "минуту"
    if 2 <= b <= 4:
        return "минуты"
    return "минут"


def mins(n: int) -> str:
    return f"{n} {min_word(n)}"


def flight_for(state: State) -> Flight:
    data = state.flight
    if not data:
        return FLIGHT
    return Flight(
        origin=str(data["origin"]), destination=str(data["destination"]),
        number=str(data["number"]), dep=int(data["dep"]), board=int(data["board"]),
        gate=int(data["gate"]), desk=int(data["desk"]),
    )


def flight_route(state: State, terminal: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    terminal = terminal or TERMINAL
    flight = flight_for(state)
    nodes = {node["id"] for node in terminal["nodes"]}
    start = f"desk_{flight.desk}"
    if state.route_start in nodes:
        start = state.route_start
    elif state.step == WAIT_STEP and "security_exit" in nodes:
        start = "security_exit"
    if start not in nodes:
        start = "entrance"
    try:
        return build_route(start, f"gate_{flight.gate}", terminal=terminal, pace=state.pace or "slow")
    except ValueError:
        return None


def walk_min(state: State, terminal: Optional[Dict[str, Any]] = None) -> int:
    route = flight_route(state, terminal)
    return route["duration_min"] if route else 0


def leave_at(state: State, terminal: Optional[Dict[str, Any]] = None) -> int:
    return flight_for(state).board - math.ceil(walk_min(state, terminal) * 1.5) - 10


def road_left(state: State, terminal: Optional[Dict[str, Any]] = None) -> int:
    route = flight_route(state, terminal)
    if not route or state.road >= len(route["steps"]):
        return 0
    return route["steps"][state.road]["remaining_min"]


@dataclass(frozen=True)
class Status:
    c: str  # ok | soft | go
    h: str
    p: str


def status(state: State, terminal: Optional[Dict[str, Any]] = None) -> Status:
    m, L = state.clock, leave_at(state, terminal)
    flight = flight_for(state)
    if state.step >= 6:
        return Status("ok", "Вы у выхода", f"Начало посадки в {fmt(flight.board)}.")
    walk = walk_min(state, terminal)
    if not walk:
        return Status("soft", "Уточните дорогу к выходу", "Воспользуйтесь указателями или обратитесь за помощью.")
    if m >= flight.board:
        return Status("go", "Время начала посадки наступило", "Уточните статус на табло и следуйте к выходу.")
    if m >= L:
        return Status("go", f"Пора идти к выходу № {flight.gate}",
                      f"Дорога займёт около {walk} мин.")
    if m >= L - 15:
        return Status("soft", "Скоро пора идти", f"Через {mins(L - m)}. Допейте чай и соберите вещи.")
    return Status("ok", f"К выходу пора идти в {fmt(L)}", f"Дорога займёт около {walk} мин.")
