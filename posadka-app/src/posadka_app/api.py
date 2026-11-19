"""Мост JS <-> Python: единственный объект, доступный странице (js_api)."""
from __future__ import annotations

import threading
from typing import Any, Dict

from posadka_core import Session
from posadka_ui import SCROLL_ACTS, build_view

from .storage import StateStore
from .sync import SessionSync


class Api:
    """Публичные методы вызываются из bridge.js. Служебное — с «_»."""

    def __init__(self, session: Session, store: StateStore,
                 sync: SessionSync | None = None) -> None:
        self._session = session
        self._store = store
        self._sync = sync
        self._terminal_loaded = False
        self._lock = threading.Lock()

    def _view(self, scroll_top: bool = False) -> Dict[str, Any]:
        view = build_view(self._session, scroll_top)
        state = self._session.state.to_dict()
        self._store.save(state)
        if self._sync is not None:
            self._sync.push_state(state)
        return view

    def boot(self, _=None) -> Dict[str, Any]:
        with self._lock:
            if self._sync is not None and not self._terminal_loaded:
                terminal = self._sync.fetch_terminal()
                if terminal is not None:
                    self._session.terminal = terminal
                self._terminal_loaded = True
            return self._view()

    def act(self, act: str) -> Dict[str, Any]:
        with self._lock:
            name, _, value = act.partition(":")
            if name == "bookingGo":
                number = value.strip().upper()
                if len(number) != 6 or not number.isalnum():
                    self._session.banner = ("Проверьте номер брони", "Нужны 6 латинских букв и цифр, например ABC123.")
                elif self._sync is None:
                    self._session.banner = ("Нет подключения к базе", "Откройте пример рейса или запустите сервер и повторите попытку.")
                else:
                    try:
                        ticket = self._sync.fetch_ticket(number)
                    except Exception:
                        self._session.banner = ("Сервер не отвечает", "Проверьте подключение или откройте пример рейса.")
                    else:
                        if ticket is None:
                            self._session.banner = ("Билет не найден", "Проверьте номер. Для демонстрации подойдут ABC123 и DEF456.")
                        else:
                            self._session.banner = None
                            self._session.apply_ticket(ticket)
            elif name == "buddyFind":
                if not self._session.state.ticket:
                    self._session.banner = ("Сначала добавьте рейс", "Попутчик подбирается среди пассажиров того же рейса.")
                elif self._sync is None:
                    self._session.dispatch(act)
                    self._session.banner = ("Офлайн-режим", "Показан демонстрационный пример, реальный поиск недоступен.")
                else:
                    try:
                        result = self._sync.find_buddy(self._session.state.to_dict())
                    except Exception:
                        self._session.banner = ("Поиск недоступен", "Не удалось связаться с сервером. Попробуйте позже.")
                    else:
                        self._session.banner = None
                        self._session.state.buddy = True
                        self._session.state.buddy_data = result
            elif name == "buddyCancel":
                if self._sync is not None:
                    try:
                        self._sync.cancel_buddy()
                    except Exception:
                        pass
                self._session.dispatch(act)
            else:
                self._session.dispatch(act)
            if self._sync is not None:
                self._sync.push_act_event(act, self._session.state.to_dict())
            return self._view(scroll_top=name in SCROLL_ACTS)

    def calm_tick(self, _=None) -> Dict[str, Any]:
        with self._lock:
            r = self._session.calm_tick()
            if r is None:
                return {"view": self._view()}
            if r["finished"]:
                return {"view": self._view()}
            return {"text": r["text"], "left": r["left"], "effects": self._session.take_effects()}
