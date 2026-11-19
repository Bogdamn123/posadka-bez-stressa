"""posadka-core: логика приложения «Посадка без стресса»."""
from .data import FLIGHT, PACE_NAME, ROAD, STEPS  # noqa: F401
from .logic import flight_for, fmt, leave_at, min_word, mins, road_left, status, walk_min  # noqa: F401
from .session import Session  # noqa: F401
from .state import Breath, State  # noqa: F401
from .terminal import build_route, terminal_payload  # noqa: F401

__version__ = "1.1.0"
