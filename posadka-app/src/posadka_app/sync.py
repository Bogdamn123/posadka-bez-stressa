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

from .storage import read_json, write_json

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


def _post_json(url: str, payload: Dict[str, Any], timeout: float = 1.5, method: str = "POST") -> Dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


class SessionSync:
    """Отправляет снимки состояния и события в базу, не блокируя интерфейс."""

    def __init__(self, session_id: str, base_url: Optional[str] = None) -> None:
        self.session_id = session_id
        self.base_url = (base_url or server_url()).rstrip("/")
        self._last_state: Optional[str] = None
        self._account_file: Optional[Path] = None
        self.account_token = ""

    @classmethod
    def for_store(cls, store_path: Path, base_url: Optional[str] = None) -> "SessionSync":
        sync = cls(load_or_create_session_id(store_path.parent), base_url)
        sync._account_file = store_path.with_name("account_session.json")
        saved = read_json(sync._account_file) or {}
        if saved.get("server") == sync.base_url and isinstance(saved.get("token"), str):
            sync.account_token = saved["token"]
        return sync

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

    def set_demo_gate(self, changed: bool) -> Dict[str, Any]:
        value = "true" if changed else "false"
        url = f"{self.base_url}/api/demo/gate?changed={value}"
        req = urllib.request.Request(url, method="PUT")
        with urllib.request.urlopen(req, timeout=1.5) as response:
            return json.load(response)

    def request_help(self, location: Optional[str]) -> Dict[str, Any]:
        result = _post_json(f"{self.base_url}/api/help-requests",
                            {"kind": "vol", "session_id": self.session_id, "location_node": location})
        self._fire_and_forget("POST", "/api/events", {"kind": "vol", "session_id": self.session_id})
        return result

    def fetch_help(self, request_id: int) -> Dict[str, Any]:
        query = urllib.parse.urlencode({"session_id": self.session_id})
        return _get_json(f"{self.base_url}/api/help-requests/{request_id}?{query}")

    def cancel_help(self, request_id: int) -> Dict[str, Any]:
        return _post_json(f"{self.base_url}/api/help-requests/{request_id}",
                          {"status": "cancelled", "session_id": self.session_id}, method="PATCH")

    def clear_account(self) -> None:
        self.account_token = ""
        if self._account_file:
            write_json(self._account_file, {})

    def account_request(self, path: str, method: str = "GET",
                        payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"}
        if self.account_token:
            headers["Authorization"] = f"Bearer {self.account_token}"
        request = urllib.request.Request(f"{self.base_url}/api/{path}", data, headers, method=method)
        with urllib.request.urlopen(request, timeout=3) as response:
            return json.load(response)

    def sign_in(self, mode: str, fields: Dict[str, str]) -> Dict[str, Any]:
        result = self.account_request(f"account/{mode}?desktop=true", "POST", fields)
        self.account_token = result["token"]
        if self._account_file:
            write_json(self._account_file, {"server": self.base_url, "token": self.account_token})
        return result["account"]

    def find_buddy(self, state: Dict[str, Any]) -> Dict[str, Any]:
        flight = state.get("flight") or {}
        flight_id = flight.get("flight_id")
        if not flight_id:
            number = urllib.parse.quote(flight.get("number") or "SU 1234")
            flight_id = _get_json(f"{self.base_url}/api/flights/{number}")["id"]
        return self.account_request("buddy/search", "POST", {
            "flight_id": flight_id, "pace": state.get("pace") or "slow", "consent": True,
        })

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
