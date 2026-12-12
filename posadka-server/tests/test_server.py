"""Тесты API сервера БД (без поднятия сокета — через TestClient)."""
from __future__ import annotations

def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_flight(client):
    r = client.get("/api/flight")
    assert r.status_code == 200
    data = r.json()
    assert data["number"] == "SU 1234"
    assert data["gate"] == 24
    assert data["dep_time"] == "14:35"


def test_session_roundtrip(client):
    state = {"screen": "flight", "pace": "slow", "step": 3, "road": 0,
             "clock": 800, "ticket": True, "vol": False, "buddy": True,
             "speak": True, "size": 2, "contrast": 0, "hist": ["start"]}
    r = client.put("/api/sessions/abc123", json={"state": state})
    assert r.status_code == 200

    r = client.get("/api/sessions/abc123")
    assert r.status_code == 200
    data = r.json()
    assert data["screen"] == "flight"
    assert data["buddy"] == 1
    assert data["state"]["hist"] == ["start"]


def test_session_update_keeps_created(client):
    client.put("/api/sessions/s1", json={"state": {"screen": "pace", "step": 0}})
    first = client.get("/api/sessions/s1").json()
    client.put("/api/sessions/s1", json={"state": {"screen": "flight", "step": 2}})
    second = client.get("/api/sessions/s1").json()
    assert first["created_at"] == second["created_at"]
    assert second["step"] == 2


def test_session_404(client):
    assert client.get("/api/sessions/nope").status_code == 404


# ---------- рейсы и билеты ----------

def test_flights_seeded(client):
    r = client.get("/api/flights")
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) >= 3
    su = next(f for f in items if f["number"] == "SU 1234")
    assert su["gate"] == 24
    assert su["dep_time"] == "14:35"
    assert su["date"] == su["dep_at"][:10]


def test_flight_by_number_and_404(client):
    r = client.get("/api/flights/SU 2078")
    assert r.status_code == 200
    assert r.json()["destination"] == "Санкт-Петербург"
    assert client.get("/api/flights/XX 999").status_code == 404


def test_ticket_lookup(client):
    r = client.get("/api/tickets/def456")  # регистр не важен
    assert r.status_code == 200
    t = r.json()
    assert t["passenger"] == "Мария Иванова"
    assert t["flight_number"] == "SU 1234"
    assert t["needs_assistance"] == 1
    assert t["gate"] == 24


def test_ticket_404(client):
    assert client.get("/api/tickets/NOPE").status_code == 404


# ---------- волонтёры и организаторы ----------

def test_volunteers_and_staff_seeded(client):
    vols = client.get("/api/volunteers").json()["items"]
    assert len(vols) == 3
    assert all(v["active"] == 1 and v["phone"] for v in vols)
    staff = client.get("/api/staff").json()["items"]
    assert any(s["role"] == "Организатор" for s in staff)


# ---------- заявки на помощь ----------

def test_help_request_auto_assigns_volunteer(client):
    r = client.post("/api/help-requests",
                    json={"kind": "buddyFind", "session_id": "s1"})
    assert r.status_code == 201
    req = r.json()
    assert req["status"] == "assigned"
    assert req["volunteer_name"]  # волонтёр назначен
    assert req["volunteer_phone"]


def test_help_request_status_flow(client):
    req = client.post("/api/help-requests", json={"kind": "vol"}).json()
    r = client.patch(f"/api/help-requests/{req['id']}", json={"status": "done"})
    assert r.status_code == 200
    assert r.json()["status"] == "done"

    r = client.get("/api/help-requests", params={"status": "done"})
    assert any(i["id"] == req["id"] for i in r.json()["items"])

    assert client.patch(f"/api/help-requests/{req['id']}",
                        json={"status": "bogus"}).status_code == 422
    assert client.patch("/api/help-requests/9999",
                        json={"status": "done"}).status_code == 404


def test_help_request_rating(client):
    req = client.post("/api/help-requests", json={"kind": "buddyFind"}).json()
    r = client.patch(f"/api/help-requests/{req['id']}",
                     json={"status": "done", "rating": 5})
    assert r.status_code == 200
    assert r.json()["rating"] == 5
    assert client.patch(f"/api/help-requests/{req['id']}",
                        json={"rating": 9}).status_code == 422


# ---------- пассажиры, типы помощи, схема, смены, объявления ----------

def test_assistance_types_seeded(client):
    items = client.get("/api/assistance-types").json()["items"]
    codes = {t["code"] for t in items}
    assert {"MAAS", "WCHR", "WCHS", "WCHC", "BLND", "DEAF", "DPNA", "UMNR"} <= codes


def test_ticket_has_ssr(client):
    t = client.get("/api/tickets/DEF456").json()
    assert t["ssr_code"] == "WCHR"
    assert "коляска" in t["ssr_name"].lower()
    t = client.get("/api/tickets/ABC123").json()
    assert t["ssr_code"] is None


def test_passengers(client):
    items = client.get("/api/passengers").json()["items"]
    assert len(items) == 4

    r = client.post("/api/passengers", json={"name": "Тест Тестов", "language": "en"})
    assert r.status_code == 201
    pid = r.json()["id"]
    card = client.get(f"/api/passengers/{pid}").json()
    assert card["name"] == "Тест Тестов"
    assert card["tickets"] == []

    # у seeded-пассажира билет привязан
    maria = next(p for p in client.get("/api/passengers").json()["items"]
                 if p["name"] == "Мария Иванова")
    card = client.get(f"/api/passengers/{maria['id']}").json()
    assert card["tickets"][0]["number"] == "DEF456"

    assert client.get("/api/passengers/9999").status_code == 404


def test_pois_seeded(client):
    items = client.get("/api/pois").json()["items"]
    assert len(items) >= 8
    kinds = {p["kind"] for p in items}
    assert {"gate", "desk", "lift", "help_point"} <= kinds
    gate = next(p for p in items if p.get("node_id") == "gate_24")
    assert gate["name"] == "Выход № 24" and gate["floor"] == 2

    only_cafe = client.get("/api/pois", params={"kind": "cafe"}).json()["items"]
    assert all(p["kind"] == "cafe" for p in only_cafe)


def test_shifts(client):
    from datetime import date
    items = client.get("/api/shifts", params={"date": str(date.today())}).json()["items"]
    assert len(items) == 2  # Ольга дежурит завтра
    assert items[0]["volunteer_name"]
    all_shifts = client.get("/api/shifts").json()["items"]
    assert len(all_shifts) == 3


def test_announcements(client):
    items = client.get("/api/announcements").json()["items"]
    assert len(items) == 1
    assert "выход" in items[0]["title"].lower()

    r = client.post("/api/announcements",
                    json={"title": "Тест", "text": "Объявление"})
    assert r.status_code == 201
    assert len(client.get("/api/announcements").json()["items"]) == 2


# ---------- отзывы и статистика ----------

def test_feedback_flow(client):
    r = client.post("/api/feedback",
                    json={"name": "Анна", "text": "Очень спокойно!", "rating": 5})
    assert r.status_code == 201

    r = client.get("/api/feedback")
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["name"] == "Анна"
    assert items[0]["rating"] == 5


def test_feedback_validation(client):
    assert client.post("/api/feedback",
                       json={"name": "", "text": "x", "rating": 5}).status_code == 422
    assert client.post("/api/feedback",
                       json={"name": "A", "text": "x", "rating": 9}).status_code == 422


def test_events_and_stats(client):
    client.put("/api/sessions/s1", json={"state": {"screen": "flight"}})
    client.post("/api/events", json={"kind": "buddyFind", "session_id": "s1"})
    client.post("/api/events", json={"kind": "tick", "session_id": "s1"})
    client.post("/api/help-requests", json={"kind": "buddyFind", "session_id": "s1"})
    client.post("/api/feedback", json={"name": "Иван", "text": "Хорошо", "rating": 4})

    stats = client.get("/api/stats").json()
    assert stats["sessions_total"] == 1
    assert stats["sessions_today"] == 1
    assert stats["help_requests"] == 1  # tick не считается запросом помощи
    assert stats["help_open"] == 1
    assert stats["volunteers_active"] == 3
    assert stats["flights_today"] == 2  # SU 1234 и SU 2078 — сегодня, DP 452 — завтра
    assert stats["feedback_count"] == 1
    assert stats["rating_avg"] == 4.0


def test_terminal_plan_and_accessible_route(client):
    terminal = client.get("/api/terminal").json()
    assert terminal["is_demo"] is True
    assert [floor["number"] for floor in terminal["floors"]] == [2, 3]
    assert all(floor["areas"] and floor["fixtures"] for floor in terminal["floors"])
    assert len(terminal["nodes"]) >= 25
    assert len(terminal["edges"]) >= 25

    route = client.get("/api/navigation/route", params={
        "from": "desk_12", "to": "gate_24", "accessible": "true"
    }).json()
    assert route["node_ids"][0] == "desk_12"
    assert route["node_ids"][-1] == "gate_24"
    assert "lift_1" in route["node_ids"]
    assert "stairs_1" not in route["node_ids"]
    assert route["distance_m"] > 0
    assert len(route["steps"]) >= 5


def test_navigation_route_validation(client):
    response = client.get("/api/navigation/route", params={"from": "bad", "to": "gate_24"})
    assert response.status_code == 404


def test_help_request_has_location(client):
    response = client.post("/api/help-requests", json={
        "kind": "vol", "session_id": "s1", "location_node": "cafe_1"
    })
    assert response.status_code == 201
    assert response.json()["location_node"] == "cafe_1"
    assert response.json()["location_name"] == "Кафе «Пекарня»"
    assert response.json()["location_floor"] == 3


def test_help_request_retry_returns_active_request(client):
    payload = {"kind": "vol", "session_id": "demo-session"}
    first = client.post("/api/help-requests", json=payload).json()
    retry = client.post("/api/help-requests", json=payload).json()
    assert retry["id"] == first["id"]
    path = f"/api/help-requests/{first['id']}"
    assert client.get(path, params={"session_id": "another-session"}).status_code == 404
    assert client.get(path, params={"session_id": payload["session_id"]}).json()["status"] == "assigned"
    assert client.patch(path, json={"status": "cancelled", "session_id": "another-session"}).status_code == 404
    assert client.patch(path, json={"status": "cancelled", "session_id": payload["session_id"]}).json()["status"] == "cancelled"


def test_flight_updates(client):
    initial = client.get("/api/tickets/ABC123").json()
    changed = client.put("/api/demo/gate", params={"changed": "true"}).json()
    assert initial["gate"] == 24 and changed["gate"] == 25
    assert changed["previous_gate"] == 24
    flight = client.get("/api/flights/SU 1234").json()
    assert flight["gate"] == client.get("/api/tickets/DEF456").json()["gate"] == 25
    route = client.get("/api/navigation/route", params={"from": "desk_12", "to": "gate_25"}).json()
    assert route["end"] == "gate_25" and not any(step["kind"] == "stairs" for step in route["steps"])
    assert client.put("/api/demo/gate", params={"changed": "true"}).json() == changed
    items = client.get(f"/api/flights/{flight['id']}/updates").json()["items"]
    assert len(items) == 1
    assert items[0]["kind"] == "gate"
    assert items[0]["new_value"] == "25"
    reset = client.put("/api/demo/gate", params={"changed": "false"}).json()
    assert reset["gate"] == 24 and reset["previous_gate"] is None


def test_old_database_is_migrated(tmp_path, postgres_dsn):
    import sqlite3
    from posadka_server.db import Database
    from posadka_server.migrate_sqlite import migrate

    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE sessions (id TEXT PRIMARY KEY);
            CREATE TABLE flights (id INTEGER PRIMARY KEY AUTOINCREMENT);
            CREATE TABLE tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT NOT NULL UNIQUE,
                passenger TEXT NOT NULL, flight_id INTEGER NOT NULL, seat TEXT,
                needs_assistance INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE pois (
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                kind TEXT NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL,
                floor INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE help_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, kind TEXT NOT NULL,
                note TEXT, status TEXT NOT NULL DEFAULT 'new', volunteer_id INTEGER,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            INSERT INTO pois (name, kind, x, y, floor)
            VALUES ('Выход № 24', 'gate', 280, 60, 2);
            INSERT INTO help_requests (id, kind, created_at, updated_at)
            VALUES (50, 'vol', '2026-01-01', '2026-01-01');
        """)
    assert migrate(path, postgres_dsn)["help_requests"] == 1
    db = Database(postgres_dsn)
    assert db.get_help_request(50)["status"] == "new"
    assert db.create_help_request("vol", "another-session")["id"] == 51
    terminal = db.get_terminal()
    assert any(node["id"] == "gate_24" for node in terminal["nodes"])
    assert db.list_pois()[0]["node_id"] == "entrance"
