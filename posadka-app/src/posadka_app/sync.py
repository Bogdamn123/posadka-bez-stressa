"""Обмен билетами, планом, состоянием и заявками с общей базой данных.

Приложение работает и без сервера: при любой сетевой ошибке синхронизация
молча пропускается. Адрес сервера задаётся переменной окружения
`POSADKA_SERVER_URL`, по умолчанию — http://127.0.0.1:7100.
"""
from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

DEFAULT_SERVER_URL = "http://127.0.0.1:7100"
ENV_URL = "POSADKA_SERVER_URL"

# действия интерфейса, которые создают заявку на сопровождение
HELP_ACTS = ("vol",)


def server_url() -> str:
    return os.environ.get(ENV_URL, DEFAULT_SERVER_URL).rstrip("/")


def load_or_create_session_id(directory: Path) -> str:
    """Стабильный идентификатор установки приложения (файл session_id.txt)."""
    path = directory / "session_id.txt"
    try:
        sid = path.read_text(encoding="utf-8").strip()
        if sid:
            return sid
    except OSError:
        pass
    sid = uuid.uuid4().hex
    try:
        path.write_text(sid, encoding="utf-8")
    except OSError:
        pass
    return sid


def _request(method: str, url: str, payload: Dict[str, Any], timeout: float = 1.5) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout):
        pass


def _get_json(url: str, timeout: float = 1.5) -> Dict[str, Any]:
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _post_json(url: str, payload: Dict[str, Any], timeout: float = 1.5) -> Dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


class SessionSync:
    """Отправляет снимки состояния и события в базу, не блокируя интерфейс."""

    def __init__(self, session_id: str, base_url: Optional[str] = None) -> None:
        self.session_id = session_id
        self.base_url = (base_url or server_url()).rstrip("/")
        self._last_state: Optional[str] = None

    @classmethod
    def for_store(cls, store_path: Path, base_url: Optional[str] = None) -> "SessionSync":
        return cls(load_or_create_session_id(store_path.parent), base_url)

    # ---------- внутреннее ----------
    def _fire_and_forget(self, method: str, path: str, payload: Dict[str, Any]) -> None:
        def worker() -> None:
            try:
                _request(method, f"{self.base_url}{path}", payload)
            except Exception:
                pass  # сервер не поднят / нет сети — приложению всё равно

        threading.Thread(target=worker, daemon=True).start()

    # ---------- наружу ----------
    def fetch_terminal(self) -> Optional[Dict[str, Any]]:
        try:
            data = _get_json(f"{self.base_url}/api/terminal")
            if data.get("nodes") and data.get("floors") and data.get("edges"):
                return data
        except Exception:
            pass
        return None

    def fetch_ticket(self, number: str) -> Optional[Dict[str, Any]]:
        url = f"{self.base_url}/api/tickets/{urllib.parse.quote(number)}"
        try:
            data = _get_json(url)
            if data.get("flight_number") and data.get("gate") is not None:
                return data
            return None
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            raise

    def find_buddy(self, state: Dict[str, Any]) -> Dict[str, Any]:
        flight = state.get("flight") or {}
        if not flight and not state.get("ticket"):
            raise ValueError("Сначала добавьте рейс")
        board = int(flight.get("board", 14 * 60))
        arrival = max(0, board - 60)
        payload = {
            "session_id": self.session_id,
            "flight_id": flight.get("flight_id"),
            "flight_number": flight.get("number", "SU 1234"),
            "display_name": flight.get("display_name", "Пассажир"),
            "pace": state.get("pace") or "slow",
            "language": "ru",
            "arrival_time": f"{arrival // 60:02d}:{arrival % 60:02d}",
            "meeting_node": "cafe_1",
            "consent": True,
        }
        return _post_json(f"{self.base_url}/api/buddy-requests", payload)

    def cancel_buddy(self) -> Dict[str, Any]:
        return _post_json(f"{self.base_url}/api/buddy-requests/cancel",
                          {"session_id": self.session_id})

    def push_state(self, state: Dict[str, Any]) -> None:
        """Отправить снимок состояния (одинаковые подряд не шлём)."""
        marker = json.dumps(state, ensure_ascii=False, sort_keys=True)
        if marker == self._last_state:
            return
        self._last_state = marker
        self._fire_and_forget("PUT", f"/api/sessions/{self.session_id}",
                              {"state": state})

    def push_act_event(self, act: str, state: Optional[Dict[str, Any]] = None) -> None:
        """Записать событие действия, если оно относится к запросам помощи.

        Параллельно создаётся заявка на помощь — сервер назначит волонтёра,
        а организаторы увидят её в списке заявок.
        """
        name = act.partition(":")[0]
        if name in ("vol", "buddyFind"):
            self._fire_and_forget("POST", "/api/events",
                                  {"kind": name, "session_id": self.session_id})
        if name in HELP_ACTS:
            location = None
            if state and state.get("screen") in ("road", "map"):
                road = int(state.get("road", 0))
                if road >= 3:
                    gate = (state.get("flight") or {}).get("gate", 24)
                    location = f"gate_{gate}"
                else:
                    location = ("cafe_1", "board_1", "lift_1")[road]
            self._fire_and_forget("POST", "/api/help-requests",
                                  {"kind": name, "session_id": self.session_id,
                                   "location_node": location})
