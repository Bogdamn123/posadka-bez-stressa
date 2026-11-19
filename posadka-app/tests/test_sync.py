"""Тесты синхронизации приложения с сервером БД."""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from posadka_app.sync import SessionSync, load_or_create_session_id, server_url


class _Handler(BaseHTTPRequestHandler):
    received = []  # (method, path, body)

    def _handle(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        type(self).received.append((self.command, self.path, body))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    do_PUT = do_POST = _handle

    def log_message(self, *args):  # не шуметь в тестах
        pass


@pytest.fixture()
def http_server():
    _Handler.received = []
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def wait_for(predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def test_session_id_stable(tmp_path):
    first = load_or_create_session_id(tmp_path)
    assert first
    assert load_or_create_session_id(tmp_path) == first


def test_default_url(monkeypatch):
    monkeypatch.delenv("POSADKA_SERVER_URL", raising=False)
    assert server_url() == "http://127.0.0.1:7100"
    monkeypatch.setenv("POSADKA_SERVER_URL", "http://example:9000/")
    assert server_url() == "http://example:9000"


def test_push_state(http_server):
    sync = SessionSync("sid-1", base_url=http_server)
    sync.push_state({"screen": "flight", "step": 2})
    assert wait_for(lambda: len(_Handler.received) == 1)
    method, path, body = _Handler.received[0]
    assert method == "PUT"
    assert path == "/api/sessions/sid-1"
    assert body["state"]["screen"] == "flight"


def test_push_state_deduplicates(http_server):
    sync = SessionSync("sid-1", base_url=http_server)
    sync.push_state({"screen": "flight"})
    sync.push_state({"screen": "flight"})  # то же состояние — не шлём
    time.sleep(0.3)
    assert len(_Handler.received) == 1


def test_push_act_event_filters(http_server):
    sync = SessionSync("sid-1", base_url=http_server)
    sync.push_act_event("buddyFind")   # только событие поиска, не заявка на помощь
    sync.push_act_event("go:map")      # обычная навигация — не пишем
    assert wait_for(lambda: len(_Handler.received) == 1)
    method, path, body = _Handler.received[0]
    assert path == "/api/events"
    assert body["kind"] == "buddyFind"


def test_offline_server_does_not_raise():
    sync = SessionSync("sid-1", base_url="http://127.0.0.1:1")  # порт закрыт
    sync.push_state({"screen": "start"})
    sync.push_act_event("vol")
    time.sleep(0.3)  # ошибки в фоне проглатываются, приложение живёт


def test_fetch_terminal(monkeypatch):
    payload = {"nodes": [{"id": "gate_24"}], "floors": [{"number": 2}], "edges": [{"from": "lift_2", "to": "gate_24"}]}
    monkeypatch.setattr("posadka_app.sync._get_json", lambda url: payload)
    assert SessionSync("sid-1").fetch_terminal() == payload


def test_fetch_terminal_offline(monkeypatch):
    def fail(url):
        raise OSError("offline")
    monkeypatch.setattr("posadka_app.sync._get_json", fail)
    assert SessionSync("sid-1").fetch_terminal() is None


def test_help_event_includes_route_location(http_server):
    sync = SessionSync("sid-1", base_url=http_server)
    sync.push_act_event("vol", {"screen": "map", "road": 1})
    assert wait_for(lambda: len(_Handler.received) == 2)
    bodies = {p: b for _, p, b in _Handler.received}
    assert bodies["/api/help-requests"]["location_node"] == "board_1"


def test_fetch_ticket(monkeypatch):
    payload = {"flight_number": "SU 1234", "gate": 24}
    monkeypatch.setattr("posadka_app.sync._get_json", lambda url: payload)
    assert SessionSync("sid-1").fetch_ticket("ABC123") == payload


def test_help_event_uses_ticket_gate(http_server):
    sync = SessionSync("sid-1", base_url=http_server)
    sync.push_act_event("vol", {"screen": "road", "road": 3, "flight": {"gate": 8}})
    assert wait_for(lambda: len(_Handler.received) == 2)
    bodies = {p: b for _, p, b in _Handler.received}
    assert bodies["/api/help-requests"]["location_node"] == "gate_8"


def test_find_buddy_payload(monkeypatch):
    captured = {}
    def post(url, payload):
        captured.update(payload)
        return {"status": "searching", "match": None}
    monkeypatch.setattr("posadka_app.sync._post_json", post)
    result = SessionSync("sid-1").find_buddy({
        "ticket": True, "pace": "aid",
        "flight": {"number": "SU 1234", "board": 840, "display_name": "Анна"},
    })
    assert result["status"] == "searching"
    assert captured["session_id"] == "sid-1"
    assert captured["flight_number"] == "SU 1234"
    assert captured["arrival_time"] == "13:00"
    assert captured["pace"] == "aid"
    assert captured["consent"] is True
