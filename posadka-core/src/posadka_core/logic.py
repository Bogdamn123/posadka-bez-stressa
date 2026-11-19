"""Расчёты: форматирование времени, длительность пути, статус."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .data import FLIGHT, ROAD, ROUTE_M, SPEED, Flight
from .state import State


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


def walk_min(state: State) -> int:
    v = SPEED[state.pace or "slow"]
    return math.ceil(ROUTE_M / v / 60 + ROUTE_M / 300)


def leave_at(state: State) -> int:
    return flight_for(state).board - math.ceil(walk_min(state) * 1.5) - 10


def road_left(state: State) -> int:
    return sum(r["min"] for r in ROAD[state.road:])


@dataclass(frozen=True)
class Status:
    c: str  # ok | soft | go
    h: str
    p: str


def status(state: State) -> Status:
    m, L = state.clock, leave_at(state)
    flight = flight_for(state)
    if state.step >= 6:
        return Status("ok", "Вы на месте", f"Отдыхайте. Посадка началась в {fmt(flight.board)}.")
    if m >= flight.board:
        return Status("go", "Посадка идёт", "Вам хватит времени дойти спокойно. Нажмите «Дорога».")
    if m >= L:
        return Status("go", f"Пора идти к выходу № {flight.gate}",
                      f"Дорога займёт около {mins(walk_min(state))}. Вам не нужно торопиться.")
    if m >= L - 15:
        return Status("soft", "Скоро пора идти", f"Через {mins(L - m)}. Допейте чай и соберите вещи.")
    return Status("ok", "Всё хорошо, время есть", f"Мы скажем, когда идти. Это будет около {fmt(L)}.")
