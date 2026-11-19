"""Контроллер: обрабатывает действия пользователя и меняет состояние.

Побочные эффекты интерфейса (голос, баннер) не выполняются здесь — они
накапливаются в `effects` / `banner`, а оболочка приложения их применяет.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .data import (CALM_BREATH_SECONDS, CALM_WORDS, CALM_WORDS_SECONDS, LAST_STEP,
                   ROAD, START_CLOCK, STEPS)
from .logic import flight_for, fmt, leave_at, mins, road_left, status, walk_min
from .state import Breath, State
from .terminal import terminal_payload

Effect = Dict[str, Any]


class Session:
    def __init__(self, state: Optional[State] = None) -> None:
        self.state = state or State()
        self.state.boot()
        self.terminal = terminal_payload()
        self.banner: Optional[Tuple[str, str]] = None  # (заголовок, текст)
        self.effects: List[Effect] = []

    # ---------- эффекты ----------
    def say(self, text: str) -> None:
        self.effects.append({"say": text})

    def cancel_speech(self) -> None:
        self.effects.append({"cancel_speech": True})

    def take_effects(self) -> List[Effect]:
        e, self.effects = self.effects, []
        return e

    @property
    def calm_active(self) -> bool:
        return self.state.breath is not None

    # ---------- уведомления ----------
    def notify(self, h: str, p: str) -> None:
        self.banner = (h, p)
        if self.state.speak:
            self.say(f"{h}. {p}")

    def tick(self, n: int) -> None:
        s = self.state
        before, after, L = s.clock, s.clock + n, leave_at(s)
        s.clock = after
        if s.step < 6:
            if before < L - 15 <= after < L:
                self.notify("Скоро начнётся посадка", "Допейте чай и соберите вещи. Мы напомним, когда идти.")
            elif before < L <= after:
                self.notify(f"Пора идти к выходу № {flight_for(s).gate}",
                            f"Дорога — около {mins(walk_min(s))}. Вам никуда не нужно торопиться.")
            elif before < L + 5 <= after and s.step < 5:
                self.notify("Вы уже идёте к выходу?", "Если нужна помощь, нажмите жёлтую кнопку «Мне нужна помощь».")
            elif before < L + 5 <= after and s.step == 5 and s.road == 0:
                self.notify("Давайте пойдём вместе", "Нажмите «Дорога». Рядом есть помощник.")

    # ---------- текст для озвучки ----------
    def current_text(self) -> str:
        s = self.state
        if s.screen == "step":
            st = STEPS[s.step]
            f = flight_for(s)
            title = st["t"].replace("№ 12", f"№ {f.desk}").replace("№ 24", f"№ {f.gate}")
            return f"Шаг {s.step + 1} из 7. {title}. {st['d']}"
        if s.screen == "road":
            r = ROAD[s.road]
            title = r["t"].replace("№ 24", f"№ {flight_for(s).gate}")
            return f"{title}. До выхода около {mins(road_left(s))}."
        if s.screen == "flight":
            st = status(s)
            return f"{st.h}. {st.p}"
        return ""

    def auto_read(self) -> None:
        if self.state.speak and self.state.screen in ("step", "road", "flight"):
            self.say(self.current_text())

    # ---------- навигация ----------
    def go(self, sc: str) -> None:
        s = self.state
        if s.breath and sc != "calm":
            self.calm_stop(silent=True)
        s.hist.append(s.screen)
        if len(s.hist) > 20:
            s.hist.pop(0)
        s.screen = sc
        self.auto_read()

    def back(self) -> None:
        s = self.state
        if s.breath:
            self.calm_stop(silent=True)
        s.screen = s.hist.pop() if s.hist else "flight"

    # ---------- «спокойствие» ----------
    def calm_start(self, mode: str) -> None:
        breath = mode == "breath"
        self.state.breath = Breath(
            mode=mode,
            left=CALM_BREATH_SECONDS if breath else CALM_WORDS_SECONDS,
            text="Вдох…" if breath else CALM_WORDS[0],
        )
        if self.state.speak:
            self.say(self.state.breath.text)

    def calm_tick(self) -> Optional[Dict[str, Any]]:
        """Вызывается раз в секунду, пока calm_active. Возвращает правку DOM."""
        b = self.state.breath
        if not b:
            return None
        b.left -= 1
        b.t += 1
        if b.mode == "breath":
            txt = "Вдох…" if (b.t % 10) < 4 else "Выдох… медленно"
        else:
            txt = CALM_WORDS[(b.t // 12) % len(CALM_WORDS)]
        changed = txt != b.text
        b.text = txt
        if changed and self.state.speak:
            self.say(txt)
        finished = b.left <= 0
        if finished:
            self.calm_stop(silent=False, finished=True)
        return {"text": txt, "left": f"Осталось {max(b.left, 0)} сек.", "finished": finished}

    def calm_stop(self, silent: bool = False, finished: bool = False) -> None:
        self.state.breath = None
        if finished:
            self.notify("Вы сделали хорошее дело", "Теперь немного спокойнее?")

    def apply_ticket(self, ticket: Dict[str, Any]) -> None:
        def minutes(key: str, iso_key: str) -> int:
            value = ticket.get(key) or ticket[iso_key][11:16]
            hours, mins_value = value.split(":")[:2]
            return int(hours) * 60 + int(mins_value)

        s = self.state
        board = minutes("board_time", "board_at")
        s.booking = str(ticket["number"]).upper()
        s.flight = {
            "number": ticket["flight_number"], "origin": ticket["origin"],
            "destination": ticket["destination"], "dep": minutes("dep_time", "dep_at"),
            "board": board, "gate": int(ticket["gate"]), "desk": int(ticket["desk"]),
            "flight_id": ticket.get("flight_id"),
            "display_name": str(ticket.get("passenger") or "Пассажир").split()[0],
        }
        s.ticket = True
        s.clock = START_CLOCK if board > START_CLOCK else max(0, board - 120)
        s.step = s.road = s.map_floor = 0
        s.vol = s.buddy = False
        s.buddy_data = {}
        s.screen = "flight" if s.pace else "pace"
        s.hist = []

    # ---------- действия ----------
    def dispatch(self, act: str) -> None:
        """Обработать data-act из интерфейса (формат «имя» или «имя:значение»)."""
        s = self.state
        a, _, v = act.partition(":")
        if a == "ok":
            self.banner = None
            self.cancel_speech()
        elif a == "demoTicket":
            s.ticket = True
            s.booking = ""
            s.flight = {}
            s.screen = "flight" if s.pace else "pace"
            s.hist = []
        elif a == "pace":
            s.pace = v
            if s.screen == "pace":
                s.screen = "flight"
                s.hist = []
        elif a == "go":
            self.go(v)
        elif a == "back":
            self.back()
        elif a == "next":
            s.step = min(s.step + 1, LAST_STEP)
            self.auto_read()
        elif a == "prevStep":
            s.step = max(s.step - 1, 0)
        elif a == "toRoad":
            s.step, s.road = 5, 0
            s.hist.append("step")
            s.screen = "road"
            self.auto_read()
        elif a == "roadNext":
            if s.road >= len(ROAD) - 1:
                s.step, s.hist, s.screen = LAST_STEP, ["flight"], "step"
            else:
                s.road += 1
            self.auto_read()
        elif a == "tick":
            self.tick(int(v))
        elif a == "reset":
            s.clock, s.step, s.road = START_CLOCK, 0, 0
            s.vol = s.buddy = False
            s.hist = []
        elif a == "read":
            self.say(self.current_text())
        elif a == "mapFloor":
            s.map_floor = int(v)
        elif a == "size":
            s.size = int(v)
        elif a == "contrastToggle":
            s.contrast = 0 if s.contrast == 2 else 2
        elif a == "speakToggle":
            s.speak = not s.speak
            if s.speak:
                self.say("Голос включён")
            else:
                self.cancel_speech()
        elif a == "calm":
            self.calm_start(v)
        elif a == "calmStop":
            self.calm_stop()
        elif a == "buddyFind":
            s.buddy = True
            s.buddy_data = {"status": "demo", "display_name": "Нина", "score": 100,
                            "reasons": ["Один рейс", "Спокойный темп", "Встреча у кафе"],
                            "meeting_name": "Кафе «Пекарня»"}
        elif a == "buddyCancel":
            s.buddy = False
            s.buddy_data = {}
        elif a == "vol":
            s.vol = True
        elif a == "volCancel":
            s.vol = False
