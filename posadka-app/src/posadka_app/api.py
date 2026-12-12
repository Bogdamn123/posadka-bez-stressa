"""Мост JS <-> Python: единственный объект, доступный странице (js_api)."""
from __future__ import annotations

import json
import threading
from urllib.error import HTTPError
from typing import Any, Dict

from posadka_core import Session
from posadka_core.data import DEMO_BOOKING
from posadka_ui import SCROLL_ACTS, build_view

from .storage import StateStore
from .sync import SessionSync
from .voice import VoicePack


class Api:
    """Публичные методы вызываются из bridge.js. Служебное — с «_»."""

    def __init__(self, session: Session, store: StateStore,
                 sync: SessionSync | None = None) -> None:
        self._session = session
        self._store = store
        self._sync = sync
        self._voice = VoicePack(store.path.parent / "voice-denis")
        self._terminal_loaded = False
        self._lock = threading.Lock()

    def _view(self, scroll_top: bool = False) -> Dict[str, Any]:
        view = build_view(self._session, scroll_top)
        view["natural_voice"] = self._voice.available()
        view["voice_download_supported"] = self._voice.supported()
        state = self._session.state.to_dict()
        self._store.save(state)
        if self._sync is not None:
            self._sync.push_state(state)
        return view

    def speech_audio(self, text: str) -> str | None:
        return self._voice.speak(text)

    def download_voice(self) -> bool:
        try:
            self._voice.install()
        except (OSError, ValueError):
            return False
        return True

    def boot(self, _=None) -> Dict[str, Any]:
        with self._lock:
            if self._sync is not None and not self._terminal_loaded:
                terminal = self._sync.fetch_terminal()
                if terminal is not None:
                    self._session.terminal = terminal
                self._terminal_loaded = True
            self._refresh_buddy()
            return self._view()

    def _refresh_buddy(self) -> bool:
        se = self._session
        if self._sync is None or not self._sync.account_token:
            return False
        before = (se.account, se.buddy_online)
        try:
            if not se.account:
                se.account = self._sync.account_request("account")
            se.buddy_online = self._sync.account_request("buddy")
        except HTTPError as error:
            if error.code == 401:
                self._sync.clear_account()
                se.account, se.buddy_online = {}, {}
        except (OSError, ValueError):
            pass
        return before != (se.account, se.buddy_online)

    def _account_error(self, error: Exception) -> None:
        message = "Проверьте подключение к серверу и попробуйте ещё раз."
        if isinstance(error, HTTPError):
            try:
                detail = json.load(error).get("detail")
                if isinstance(detail, str):
                    message = detail
                elif error.code == 422:
                    message = "Проверьте данные в форме."
            except (OSError, ValueError):
                pass
        self._session.banner = ("Не удалось выполнить действие", message)

    def account_submit(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            mode = payload.get("mode")
            if mode not in ("register", "login") or self._session.state.screen != mode:
                return self._view()
            try:
                if self._sync is None:
                    raise OSError
                keys = ("email", "password", "name") if mode == "register" else ("email", "password")
                self._session.account = self._sync.sign_in(mode, {key: payload[key] for key in keys})
                self._session.banner = None
                self._session.go("account")
                self._refresh_buddy()
            except (OSError, ValueError, KeyError) as error:
                self._account_error(error)
                view = build_view(self._session)
                return {"banner": view["banner"]}
            return self._view(scroll_top=True)

    def _account_action(self, name: str, value: str) -> None:
        try:
            if self._sync is None:
                raise OSError
            if name == "logout":
                try:
                    self._sync.account_request("account/logout", "POST")
                except HTTPError as error:
                    if error.code != 401:
                        raise
                self._sync.clear_account()
                self._session.account, self._session.buddy_online = {}, {}
            elif name == "buddyFind":
                self._session.buddy_online = self._sync.find_buddy(self._session.state.to_dict())
                self._session.dispatch("buddyCancel")
            elif name == "buddyRead":
                self._sync.account_request(f"buddy/notifications/{int(value)}/read", "POST")
                self._refresh_buddy()
            elif name == "buddyCancel":
                self._session.buddy_online = self._sync.account_request("buddy/cancel", "POST")
            elif name == "buddyInvite":
                self._session.buddy_online = self._sync.account_request(
                    "buddy/invite", "POST", {"candidate_id": int(value)})
            else:
                self._session.buddy_online = self._sync.account_request(
                    f"buddy/matches/{int(value)}", "PATCH",
                    {"status": "accepted" if name == "buddyAccept" else "declined"})
            self._session.banner = None
        except (OSError, ValueError, KeyError) as error:
            self._account_error(error)
            self._refresh_buddy()

    def refresh_flight(self, _=None) -> Dict[str, Any] | None:
        with self._lock:
            if not self._sync or self._session.state.screen in ("register", "login"):
                return None
            state = self._session.state
            changed = False
            if state.booking:
                try:
                    ticket = self._sync.fetch_ticket(state.booking)
                    changed = bool(ticket and self._session.refresh_ticket(ticket))
                except (OSError, ValueError, KeyError):
                    pass
            if state.screen == "help" and state.help_request.get("status") in ("new", "assigned"):
                try:
                    result = self._sync.fetch_help(state.help_request["id"])
                    changed = self._apply_help(result) or changed
                except (OSError, ValueError, KeyError):
                    pass
            changed = self._refresh_buddy() or changed
            return self._view() if changed else None

    def _apply_help(self, result: Dict[str, Any]) -> bool:
        state = self._session.state
        current = {key: result[key] for key in ("id", "status", "volunteer_name")}
        changed = current != state.help_request
        state.help_request = current
        state.vol = result["status"] in ("new", "assigned")
        return changed

    def _help(self, cancel: bool) -> None:
        state = self._session.state
        try:
            if self._sync is None:
                raise OSError
            if cancel:
                request_id = state.help_request.get("id")
                if not request_id:
                    return
                result = self._sync.cancel_help(request_id)
            else:
                route = self._session.route()
                location = None
                if route and (state.road or state.route_start):
                    location = self._session.current_node(route)["id"]
                result = self._sync.request_help(location)
            self._apply_help(result)
            self._session.banner = None
        except (OSError, ValueError, KeyError):
            self._session.banner = ("Не удалось подтвердить отмену" if cancel else "Не удалось подтвердить отправку",
                                    "Повторите попытку или позвоните в службу помощи.")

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
            elif name == "demoTicket":
                try:
                    ticket = self._sync.fetch_ticket(DEMO_BOOKING) if self._sync else None
                except (OSError, ValueError):
                    ticket = None
                self._session.banner = None
                if ticket:
                    self._session.apply_ticket(ticket)
                else:
                    self._session.dispatch(act)
            elif name == "demoGate" and self._session.state.ticket:
                number = self._session.state.booking
                if not number:
                    self._session.change_demo_gate(value == "change")
                elif number == DEMO_BOOKING and self._sync is not None:
                    try:
                        ticket = self._sync.set_demo_gate(value == "change")
                    except (OSError, ValueError):
                        self._session.banner = ("Связь с сервером потеряна", "Повторите попытку, когда появится сеть.")
                    else:
                        self._session.banner = None
                        self._session.refresh_ticket(ticket)
                        if value == "reset":
                            self._session.banner = None
                            self._session.dispatch("reset")
            elif name == "buddyFind" and not self._session.state.ticket:
                self._session.banner = ("Сначала добавьте рейс", "Попутчик подбирается среди пассажиров того же рейса.")
            elif name == "buddyFind" and not self._session.account:
                self._session.go("register")
            elif name == "buddyDemo":
                self._session.dispatch("buddyFind")
            elif name == "buddyCancel" and self._session.state.buddy_data.get("status") == "demo":
                self._session.dispatch(act)
            elif name in ("buddyFind", "buddyCancel", "buddyInvite", "buddyAccept", "buddyDecline",
                          "buddyRead", "logout"):
                self._account_action(name, value)
            elif name in ("vol", "volCancel"):
                self._help(name == "volCancel")
            else:
                self._session.dispatch(act)
            if self._sync is not None and name != "vol":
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
