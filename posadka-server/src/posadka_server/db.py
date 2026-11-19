"""Слой базы данных SQLite: схема, демо-данные и операции.

База — один файл `posadka.db` рядом с пакетом (путь можно переопределить).
В одной базе лежат данные и сайта, и приложения:

- `sessions`      — снимки состояния приложения (экран, шаг, темп…);
- `events`        — события приложения (запрос помощника, волонтёр…);
- `feedback`      — исторические отзывы (на сайте не отображаются);
- `flights`       — рейсы: номер, маршрут, дата/время, выход, стойка, статус;
- `flight_updates` — история изменений рейса;
- `terminal_floors`, `navigation_nodes`, `navigation_edges`, `pois` — план и маршруты;
- `tickets`       — билеты: номер, пассажир, рейс, место, «нужна помощь»;
- `volunteers`    — волонтёры: телефон, языки, зона терминала, на смене ли;
- `staff`         — организаторы и сотрудники: роль, телефон, стойка;
- `help_requests` — заявки: статус, волонтёр, последняя точка пассажира.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id          TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    screen      TEXT,
    pace        TEXT,
    step        INTEGER,
    road        INTEGER,
    clock       INTEGER,
    ticket      INTEGER,
    vol         INTEGER,
    buddy       INTEGER,
    speak       INTEGER,
    size        INTEGER,
    contrast    INTEGER,
    state_json  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT,
    kind        TEXT NOT NULL,
    payload     TEXT,
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    text        TEXT NOT NULL,
    rating      INTEGER NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS flights (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    number      TEXT NOT NULL,
    origin      TEXT NOT NULL,
    destination TEXT NOT NULL,
    dep_at      TEXT NOT NULL,    -- ISO: дата и время вылета
    board_at    TEXT NOT NULL,    -- ISO: начало посадки
    gate        INTEGER,
    desk        INTEGER,
    status      TEXT NOT NULL DEFAULT 'scheduled',
    UNIQUE(number, dep_at)
);
CREATE TABLE IF NOT EXISTS tickets (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    number            TEXT NOT NULL UNIQUE,  -- номер билета / брони
    passenger         TEXT NOT NULL,
    passenger_id      INTEGER REFERENCES passengers(id),
    flight_id         INTEGER NOT NULL REFERENCES flights(id),
    seat              TEXT,
    ssr_code          TEXT REFERENCES assistance_types(code),  -- тип помощи (IATA SSR)
    needs_assistance  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS passengers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    phone       TEXT,
    language    TEXT NOT NULL DEFAULT 'ru',
    notes       TEXT                       -- аллергии, особенности, контакт родственника
);
CREATE TABLE IF NOT EXISTS assistance_types (
    -- Справочник типов помощи по стандарту IATA SSR (Special Service Request)
    code        TEXT PRIMARY KEY,          -- MAAS, WCHR, BLND…
    name        TEXT NOT NULL,             -- «Сопровождение», «Кресло-коляска»…
    description TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS terminal_floors (
    number      INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    areas_json  TEXT NOT NULL,
    fixtures_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS navigation_nodes (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL,
    x           REAL NOT NULL,
    y           REAL NOT NULL,
    floor       INTEGER NOT NULL,
    selectable  INTEGER NOT NULL DEFAULT 0,
    accessible  INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS navigation_edges (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    from_node   TEXT NOT NULL REFERENCES navigation_nodes(id),
    to_node     TEXT NOT NULL REFERENCES navigation_nodes(id),
    kind        TEXT NOT NULL DEFAULT 'walk',
    distance    REAL,
    accessible  INTEGER NOT NULL DEFAULT 1,
    UNIQUE(from_node, to_node)
);
CREATE TABLE IF NOT EXISTS pois (
    -- Объекты на подробном плане терминала, привязанные к графу маршрутов
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    node_id     TEXT REFERENCES navigation_nodes(id),
    name        TEXT NOT NULL,
    short_name  TEXT,
    kind        TEXT NOT NULL,
    x           REAL NOT NULL,
    y           REAL NOT NULL,
    floor       INTEGER NOT NULL DEFAULT 1,
    description TEXT,
    hours       TEXT,
    accessible  INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS volunteer_shifts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    volunteer_id  INTEGER NOT NULL REFERENCES volunteers(id),
    date          TEXT NOT NULL,           -- YYYY-MM-DD
    start_time    TEXT NOT NULL,           -- HH:MM
    end_time      TEXT NOT NULL,
    zone          TEXT
);
CREATE TABLE IF NOT EXISTS announcements (
    -- Объявления организаторов: перенос выхода, задержка, важное
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    text        TEXT NOT NULL,
    active      INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS volunteers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    phone       TEXT NOT NULL,
    languages   TEXT NOT NULL DEFAULT 'ru',
    zone        TEXT,                       -- зона терминала
    active      INTEGER NOT NULL DEFAULT 1  -- на смене
);
CREATE TABLE IF NOT EXISTS staff (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    role        TEXT NOT NULL,              -- организатор, сотрудник стойки…
    phone       TEXT,
    desk        INTEGER
);
CREATE TABLE IF NOT EXISTS help_requests (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    TEXT,
    kind          TEXT NOT NULL,            -- buddyFind, vol…
    ssr_code      TEXT,                     -- тип помощи (MAAS, WCHR…), если известен
    note          TEXT,
    status        TEXT NOT NULL DEFAULT 'new',  -- new | assigned | done | cancelled
    rating        INTEGER,                  -- оценка помощи 1–5 после выполнения
    volunteer_id  INTEGER REFERENCES volunteers(id),
    location_node TEXT REFERENCES navigation_nodes(id),
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS buddy_profiles (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    TEXT NOT NULL UNIQUE,
    flight_id     INTEGER NOT NULL REFERENCES flights(id),
    display_name  TEXT NOT NULL,
    pace          TEXT NOT NULL,
    language      TEXT NOT NULL DEFAULT 'ru',
    arrival_time  TEXT NOT NULL,
    meeting_node  TEXT NOT NULL REFERENCES navigation_nodes(id),
    consent       INTEGER NOT NULL DEFAULT 0,
    active        INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS buddy_matches (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    requester_id  INTEGER NOT NULL REFERENCES buddy_profiles(id),
    candidate_id  INTEGER NOT NULL REFERENCES buddy_profiles(id),
    flight_id     INTEGER NOT NULL REFERENCES flights(id),
    score         INTEGER NOT NULL,
    reasons_json  TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'pending',
    meeting_node  TEXT NOT NULL REFERENCES navigation_nodes(id),
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    UNIQUE(requester_id, candidate_id)
);
CREATE TABLE IF NOT EXISTS flight_updates (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    flight_id   INTEGER NOT NULL REFERENCES flights(id),
    kind        TEXT NOT NULL,
    message     TEXT NOT NULL,
    old_value   TEXT,
    new_value   TEXT,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_kind ON events(kind);
CREATE INDEX IF NOT EXISTS idx_feedback_created ON feedback(created_at);
CREATE INDEX IF NOT EXISTS idx_flights_dep ON flights(dep_at);
CREATE INDEX IF NOT EXISTS idx_help_status ON help_requests(status);
CREATE INDEX IF NOT EXISTS idx_edges_from ON navigation_edges(from_node);
CREATE INDEX IF NOT EXISTS idx_edges_to ON navigation_edges(to_node);
CREATE INDEX IF NOT EXISTS idx_flight_updates ON flight_updates(flight_id, created_at);
CREATE INDEX IF NOT EXISTS idx_buddy_profiles_flight ON buddy_profiles(flight_id, active, consent);
CREATE INDEX IF NOT EXISTS idx_buddy_matches_requester ON buddy_matches(requester_id, status);
"""

# Поля состояния, которые выносятся в колонки для запросов/статистики
SESSION_COLUMNS = ("screen", "pace", "step", "road", "clock",
                   "ticket", "vol", "buddy", "speak", "size", "contrast")

HELP_EVENTS = ("buddyFind", "vol")  # «Мне нужна помощь» и вызов волонтёра

FLIGHT_STATUSES = ("scheduled", "boarding", "departed", "cancelled")
HELP_STATUSES = ("new", "assigned", "done", "cancelled")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def default_db_path() -> Path:
    """`posadka-server/posadka.db` либо путь из POSADKA_DB."""
    env = os.environ.get("POSADKA_DB")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "posadka.db"


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="minutes")


class Database:
    def __init__(self, path: "Path | str", seed: bool = True) -> None:
        self.path = Path(path)
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        if seed:
            self.seed_if_empty()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)
            self._migrate(conn)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_pois_node ON pois(node_id)")

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        """Добавляет колонки в таблицы, созданные ранними версиями схемы."""
        def columns(table: str) -> set:
            return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}

        if "passenger_id" not in columns("tickets"):
            conn.execute("ALTER TABLE tickets ADD COLUMN passenger_id INTEGER REFERENCES passengers(id)")
        if "ssr_code" not in columns("tickets"):
            conn.execute("ALTER TABLE tickets ADD COLUMN ssr_code TEXT REFERENCES assistance_types(code)")
        if "ssr_code" not in columns("help_requests"):
            conn.execute("ALTER TABLE help_requests ADD COLUMN ssr_code TEXT")
        if "rating" not in columns("help_requests"):
            conn.execute("ALTER TABLE help_requests ADD COLUMN rating INTEGER")
        if "location_node" not in columns("help_requests"):
            conn.execute("ALTER TABLE help_requests ADD COLUMN location_node TEXT REFERENCES navigation_nodes(id)")
        for name, definition in (
            ("node_id", "TEXT REFERENCES navigation_nodes(id)"),
            ("short_name", "TEXT"),
            ("description", "TEXT"),
            ("hours", "TEXT"),
            ("accessible", "INTEGER NOT NULL DEFAULT 1"),
        ):
            if name not in columns("pois"):
                conn.execute(f"ALTER TABLE pois ADD COLUMN {name} {definition}")

    # ---------- демо-данные ----------
    def seed_if_empty(self) -> None:
        """Первый запуск: справочники и демо-данные. Каждая часть заполняется
        независимо — так дозасеваются и базы, созданные ранними версиями."""
        today = datetime.now().date()
        tomorrow = today + timedelta(days=1)
        with self._connect() as conn:
            # справочник типов помощи — по стандарту IATA SSR
            if not conn.execute("SELECT COUNT(*) FROM assistance_types").fetchone()[0]:
                conn.executemany(
                    "INSERT INTO assistance_types (code, name, description) VALUES (?, ?, ?)",
                    [("MAAS", "Встреча и сопровождение",
                      "Волонтёр встречает пассажира и ведёт его по терминалу до выхода на посадку."),
                     ("WCHR", "Кресло-коляска (расстояние)",
                      "Пассажир поднимается по ступеням сам, коляска нужна на длинные расстояния."),
                     ("WCHS", "Кресло-коляска (ступени)",
                      "Пассажир не может подняться по ступеням, в салоне передвигается сам."),
                     ("WCHC", "Кресло-коляска (полная)",
                      "Пассажир не передвигается сам, нужна помощь до кресла в салоне."),
                     ("BLND", "Пассажир с нарушением зрения",
                      "Сопровождение по терминалу, озвучивание табло и указателей."),
                     ("DEAF", "Пассажир с нарушением слуха",
                      "Визуальные уведомления, сопровождение к стойке и выходу."),
                     ("DPNA", "Когнитивные особенности",
                      "Аутизм, деменция и др.: спокойный темп, сопровождающий, минимум стресса."),
                     ("UMNR", "Ребёнок без сопровождения",
                      "Ребёнок летит один: сопровождение от стойки до передачи экипажу."),
                     ("MEDA", "Медицинская помощь",
                      "Нужны лекарства под рукой, кислород или наблюдение медика."),
                     ("LANG", "Языковая помощь",
                      "Пассажир не говорит по-русски — нужен волонтёр-переводчик.")],
                )

            # пассажиры
            if not conn.execute("SELECT COUNT(*) FROM passengers").fetchone()[0]:
                conn.executemany(
                    "INSERT INTO passengers (name, phone, language, notes) VALUES (?, ?, ?, ?)",
                    [("Мария Иванова", "+7 (921) 555-01-02", "ru",
                      "Плохо ходит на длинные дистанции. Контакт дочери: +7 (921) 555-01-03."),
                     ("Анна Петрова", "+7 (911) 555-04-05", "ru",
                      "Аутизм: не подходить сзади, говорить спокойно и коротко."),
                     ("Богдан Зозуля", "+7 (999) 555-07-08", "ru", None),
                     ("Пётр Сидоров", "+7 (905) 555-09-10", "ru", None)],
                )

            if not conn.execute("SELECT COUNT(*) FROM flights").fetchone()[0]:
                flights = [
                    ("SU 1234", "Москва", "Сочи",
                     _iso(datetime.combine(today, datetime.min.time()).replace(hour=14, minute=35)),
                     _iso(datetime.combine(today, datetime.min.time()).replace(hour=14, minute=0)), 24, 12),
                    ("SU 2078", "Москва", "Санкт-Петербург",
                     _iso(datetime.combine(today, datetime.min.time()).replace(hour=16, minute=20)),
                     _iso(datetime.combine(today, datetime.min.time()).replace(hour=15, minute=50)), 8, 5),
                    ("DP 452", "Москва", "Казань",
                     _iso(datetime.combine(tomorrow, datetime.min.time()).replace(hour=9, minute=10)),
                     _iso(datetime.combine(tomorrow, datetime.min.time()).replace(hour=8, minute=40)), 15, 9),
                ]
                for number, origin, dest, dep, board, gate, desk in flights:
                    conn.execute(
                        "INSERT INTO flights (number, origin, destination, dep_at, board_at, gate, desk)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (number, origin, dest, dep, board, gate, desk),
                    )
            fid = {r["number"]: r["id"] for r in conn.execute("SELECT id, number FROM flights")}

            if not conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]:
                pid = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM passengers")}
                tickets = [
                    ("ABC123", "Богдан Зозуля", "SU 1234", "14A", None, 0),
                    ("DEF456", "Мария Иванова", "SU 1234", "14B", "WCHR", 1),
                    ("GHI789", "Пётр Сидоров", "SU 2078", "3C", None, 0),
                    ("JKL012", "Анна Петрова", "DP 452", "7F", "DPNA", 1),
                ]
                for number, passenger, flight, seat, ssr, assist in tickets:
                    conn.execute(
                        "INSERT INTO tickets (number, passenger, passenger_id, flight_id, seat,"
                        " ssr_code, needs_assistance) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (number, passenger, pid.get(passenger), fid[flight], seat, ssr, assist),
                    )

            if not conn.execute("SELECT COUNT(*) FROM volunteers").fetchone()[0]:
                conn.executemany(
                    "INSERT INTO volunteers (name, phone, languages, zone) VALUES (?, ?, ?, ?)",
                    [("Анна Смирнова", "+7 (812) 324-30-01", "ru, en", "Зал вылета"),
                     ("Игорь Петров", "+7 (812) 324-30-02", "ru", "Стойки регистрации"),
                     ("Ольга Ким", "+7 (812) 324-30-03", "ru, ko", "Выходы 20–30")],
                )

            if not conn.execute("SELECT COUNT(*) FROM volunteer_shifts").fetchone()[0]:
                vid = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM volunteers")}
                conn.executemany(
                    "INSERT INTO volunteer_shifts (volunteer_id, date, start_time, end_time, zone)"
                    " VALUES (?, ?, ?, ?, ?)",
                    [(vid["Анна Смирнова"], str(today), "08:00", "20:00", "Зал вылета"),
                     (vid["Игорь Петров"], str(today), "08:00", "20:00", "Стойки регистрации"),
                     (vid["Ольга Ким"], str(tomorrow), "07:00", "15:00", "Выходы 20–30")],
                )

            if not conn.execute("SELECT COUNT(*) FROM staff").fetchone()[0]:
                conn.executemany(
                    "INSERT INTO staff (name, role, phone, desk) VALUES (?, ?, ?, ?)",
                    [("Елена Волкова", "Организатор", "+7 (812) 324-30-10", None),
                     ("Дмитрий Орлов", "Сотрудник стойки", "+7 (812) 324-30-12", 12)],
                )

            from posadka_core.terminal import TERMINAL

            for floor in TERMINAL["floors"]:
                conn.execute(
                    """INSERT INTO terminal_floors (number, name, areas_json, fixtures_json)
                       VALUES (?, ?, ?, ?)
                       ON CONFLICT(number) DO UPDATE SET name=excluded.name,
                       areas_json=excluded.areas_json, fixtures_json=excluded.fixtures_json""",
                    (floor["number"], floor["name"], json.dumps(floor["areas"], ensure_ascii=False),
                     json.dumps(floor["fixtures"], ensure_ascii=False)),
                )
            conn.execute("DELETE FROM terminal_floors WHERE number NOT IN (2, 3)")
            for node in TERMINAL["nodes"]:
                values = (node["id"], node["name"], node["kind"], node["x"], node["y"],
                          node["floor"], int(node["kind"] != "waypoint"),
                          int(node.get("accessible", True)))
                conn.execute(
                    """INSERT INTO navigation_nodes
                       (id, name, kind, x, y, floor, selectable, accessible)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(id) DO UPDATE SET name=excluded.name, kind=excluded.kind,
                       x=excluded.x, y=excluded.y, floor=excluded.floor,
                       selectable=excluded.selectable, accessible=excluded.accessible""",
                    values,
                )
            for edge in TERMINAL["edges"]:
                conn.execute(
                    """INSERT INTO navigation_edges
                       (from_node, to_node, kind, distance, accessible)
                       VALUES (?, ?, ?, ?, ?)
                       ON CONFLICT(from_node, to_node) DO UPDATE SET kind=excluded.kind,
                       distance=excluded.distance, accessible=excluded.accessible""",
                    (edge["from"], edge["to"], edge.get("kind", "walk"), edge.get("distance"),
                     int(edge.get("accessible", True))),
                )
            old_demo_names = ("Стойка регистрации № 12", "Пункт помощи", "Кафе «Пекарня»",
                              "Туалет", "Табло", "Информационная стойка", "Лифт", "Выход № 24")
            conn.execute(
                "DELETE FROM pois WHERE node_id IS NULL AND name IN ({})".format(
                    ", ".join("?" for _ in old_demo_names)), old_demo_names)
            for node in TERMINAL["nodes"]:
                if node["kind"] == "waypoint":
                    continue
                values = (node["name"], node.get("short_name"), node["kind"], node["x"], node["y"],
                          node["floor"], node.get("description"), node.get("hours"),
                          int(node.get("accessible", True)), node["id"])
                existing = conn.execute("SELECT id FROM pois WHERE node_id = ?", (node["id"],)).fetchone()
                if existing:
                    conn.execute(
                        """UPDATE pois SET name=?, short_name=?, kind=?, x=?, y=?, floor=?,
                           description=?, hours=?, accessible=? WHERE node_id=?""", values)
                else:
                    conn.execute(
                        """INSERT INTO pois (name, short_name, kind, x, y, floor,
                           description, hours, accessible, node_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        values,
                    )

            conn.execute(
                """INSERT OR IGNORE INTO buddy_profiles
                   (session_id, flight_id, display_name, pace, language, arrival_time,
                    meeting_node, consent, active, created_at, updated_at)
                   VALUES ('demo-nina', ?, 'Нина', 'slow', 'ru', '13:00', 'cafe_1', 1, 1, ?, ?)""",
                (fid["SU 1234"], utc_now(), utc_now()),
            )

            if not conn.execute("SELECT COUNT(*) FROM announcements").fetchone()[0]:
                conn.execute(
                    "INSERT INTO announcements (title, text, created_at) VALUES (?, ?, ?)",
                    ("Изменение выхода на посадку",
                     "Сегодня после 18:00 посадка на рейс SU 2078 будет с выхода № 10 вместо № 8."
                     " Следуйте за указателями — волонтёры помогут.",
                     utc_now()),
                )

            if not conn.execute("SELECT COUNT(*) FROM flight_updates").fetchone()[0]:
                flight_id = conn.execute("SELECT id FROM flights WHERE number = 'SU 2078'").fetchone()[0]
                conn.execute(
                    """INSERT INTO flight_updates
                       (flight_id, kind, message, old_value, new_value, created_at)
                       VALUES (?, 'gate', ?, '8', '10', ?)""",
                    (flight_id, "После 18:00 выход изменён с № 8 на № 10", utc_now()),
                )

            # дозаполнить SSR-коды и связи в билетах старых баз
            conn.execute(
                "UPDATE tickets SET ssr_code = 'WCHR', needs_assistance = 1"
                " WHERE number = 'DEF456' AND ssr_code IS NULL")
            conn.execute(
                "UPDATE tickets SET ssr_code = 'DPNA', needs_assistance = 1"
                " WHERE number = 'JKL012' AND ssr_code IS NULL")
            conn.execute(
                "UPDATE tickets SET passenger_id ="
                " (SELECT id FROM passengers WHERE passengers.name = tickets.passenger)"
                " WHERE passenger_id IS NULL")

    # ---------- сессии приложения ----------
    def upsert_session(self, session_id: str, state: Dict[str, Any]) -> None:
        now = utc_now()
        cols = {k: state.get(k) for k in SESSION_COLUMNS}
        for flag in ("ticket", "vol", "buddy", "speak"):
            if cols[flag] is not None:
                cols[flag] = int(bool(cols[flag]))
        state_json = json.dumps(state, ensure_ascii=False)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (id, created_at, updated_at, {cols}, state_json)
                VALUES (:id, :now, :now, {vals}, :state_json)
                ON CONFLICT(id) DO UPDATE SET
                    updated_at = :now,
                    {updates},
                    state_json = :state_json
                """.format(
                    cols=", ".join(SESSION_COLUMNS),
                    vals=", ".join(f":{c}" for c in SESSION_COLUMNS),
                    updates=", ".join(f"{c} = :{c}" for c in SESSION_COLUMNS),
                ),
                {"id": session_id, "now": now, "state_json": state_json, **cols},
            )

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["state"] = json.loads(data.pop("state_json"))
        return data

    def count_sessions(self) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]

    # ---------- события ----------
    def add_event(self, kind: str, session_id: Optional[str] = None,
                  payload: Optional[Dict[str, Any]] = None) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO events (session_id, kind, payload, created_at) VALUES (?, ?, ?, ?)",
                (session_id, kind,
                 json.dumps(payload, ensure_ascii=False) if payload else None,
                 utc_now()),
            )
            return int(cur.lastrowid)

    # ---------- рейсы ----------
    def count_flights(self) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM flights").fetchone()[0]

    def list_flights(self, date: Optional[str] = None) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM flights"
        args: List[Any] = []
        if date:
            sql += " WHERE dep_at LIKE ?"
            args.append(f"{date}%")
        sql += " ORDER BY dep_at"
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, args).fetchall()]

    def get_flight_by_number(self, number: str) -> Optional[Dict[str, Any]]:
        """Ближайший по времени рейс с таким номером."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM flights WHERE number = ? COLLATE NOCASE ORDER BY dep_at LIMIT 1",
                (number.strip(),),
            ).fetchone()
        return dict(row) if row else None

    def list_flight_updates(self, flight_id: int) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            return [dict(row) for row in conn.execute(
                "SELECT * FROM flight_updates WHERE flight_id = ? ORDER BY id DESC", (flight_id,)
            )]

    # ---------- билеты ----------
    def get_ticket(self, number: str) -> Optional[Dict[str, Any]]:
        """Билет вместе с данными рейса, пассажира и типом помощи (SSR)."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT t.id, t.number, t.passenger, t.seat, t.needs_assistance,
                       t.ssr_code, a.name AS ssr_name, a.description AS ssr_description,
                       f.id AS flight_id, f.number AS flight_number, f.origin, f.destination,
                       f.dep_at, f.board_at, f.gate, f.desk, f.status AS flight_status
                FROM tickets t
                JOIN flights f ON f.id = t.flight_id
                LEFT JOIN assistance_types a ON a.code = t.ssr_code
                WHERE t.number = ? COLLATE NOCASE
                """,
                (number.strip(),),
            ).fetchone()
        return dict(row) if row else None

    # ---------- пассажиры ----------
    def add_passenger(self, name: str, phone: Optional[str] = None,
                      language: str = "ru", notes: Optional[str] = None) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO passengers (name, phone, language, notes) VALUES (?, ?, ?, ?)",
                (name, phone, language, notes),
            )
            return int(cur.lastrowid)

    def get_passenger(self, passenger_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM passengers WHERE id = ?",
                               (passenger_id,)).fetchone()
            if row is None:
                return None
            data = dict(row)
            data["tickets"] = [dict(r) for r in conn.execute(
                """
                SELECT t.number, t.seat, t.ssr_code, f.number AS flight_number,
                       f.destination, f.dep_at
                FROM tickets t JOIN flights f ON f.id = t.flight_id
                WHERE t.passenger_id = ?
                """,
                (passenger_id,),
            ).fetchall()]
        return data

    def list_passengers(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            return [dict(r) for r in
                    conn.execute("SELECT id, name, phone, language FROM passengers ORDER BY id").fetchall()]

    # ---------- справочник типов помощи (IATA SSR) ----------
    def list_assistance_types(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            return [dict(r) for r in
                    conn.execute("SELECT * FROM assistance_types ORDER BY code").fetchall()]

    # ---------- точки терминала ----------
    def list_pois(self, kind: Optional[str] = None) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM pois"
        args: List[Any] = []
        if kind:
            sql += " WHERE kind = ?"
            args.append(kind)
        sql += " ORDER BY id"
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, args).fetchall()]

    def get_terminal(self) -> Dict[str, Any]:
        from posadka_core.terminal import terminal_payload

        terminal = terminal_payload()
        with self._connect() as conn:
            terminal["floors"] = [
                {"number": row["number"], "name": row["name"],
                 "areas": json.loads(row["areas_json"]),
                 "fixtures": json.loads(row["fixtures_json"])}
                for row in conn.execute("SELECT * FROM terminal_floors ORDER BY number")
            ]
            terminal["nodes"] = [dict(row) for row in conn.execute(
                """SELECT n.id, n.name, n.kind, n.x, n.y, n.floor,
                          p.short_name, p.description, p.hours,
                          COALESCE(p.accessible, n.accessible) AS accessible
                   FROM navigation_nodes n
                   LEFT JOIN pois p ON p.node_id = n.id ORDER BY n.floor, n.id"""
            )]
            terminal["edges"] = [dict(row) for row in conn.execute(
                """SELECT from_node AS 'from', to_node AS 'to', kind, distance, accessible
                   FROM navigation_edges ORDER BY id"""
            )]
        return terminal

    def build_route(self, start: str, end: str, accessible: bool = True) -> Dict[str, Any]:
        from posadka_core import build_route

        return build_route(start, end, accessible, self.get_terminal())

    # ---------- смены волонтёров ----------
    def list_shifts(self, date: Optional[str] = None) -> List[Dict[str, Any]]:
        sql = """
            SELECT s.*, v.name AS volunteer_name, v.phone AS volunteer_phone
            FROM volunteer_shifts s JOIN volunteers v ON v.id = s.volunteer_id
        """
        args: List[Any] = []
        if date:
            sql += " WHERE s.date = ?"
            args.append(date)
        sql += " ORDER BY s.date, s.start_time"
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, args).fetchall()]

    # ---------- объявления ----------
    def list_announcements(self, only_active: bool = True) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM announcements"
        if only_active:
            sql += " WHERE active = 1"
        sql += " ORDER BY id DESC"
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql).fetchall()]

    def add_announcement(self, title: str, text: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO announcements (title, text, created_at) VALUES (?, ?, ?)",
                (title, text, utc_now()),
            )
            return int(cur.lastrowid)

    # ---------- волонтёры и организаторы ----------
    def list_volunteers(self, only_active: bool = True) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM volunteers"
        if only_active:
            sql += " WHERE active = 1"
        sql += " ORDER BY id"
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql).fetchall()]

    def list_staff(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM staff ORDER BY id").fetchall()]

    # ---------- заявки на помощь ----------
    def create_help_request(self, kind: str, session_id: Optional[str] = None,
                            note: Optional[str] = None, ssr_code: Optional[str] = None,
                            location_node: Optional[str] = None) -> Dict[str, Any]:
        """Новая заявка; свободный волонтёр назначается автоматически."""
        now = utc_now()
        with self._connect() as conn:
            vol = conn.execute(
                """
                SELECT v.id FROM volunteers v
                WHERE v.active = 1
                ORDER BY (SELECT COUNT(*) FROM help_requests h
                          WHERE h.volunteer_id = v.id AND h.status IN ('new', 'assigned')) ASC,
                         v.id
                LIMIT 1
                """
            ).fetchone()
            vid = vol["id"] if vol else None
            cur = conn.execute(
                "INSERT INTO help_requests (session_id, kind, ssr_code, note, status,"
                " volunteer_id, location_node, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (session_id, kind, ssr_code, note, "assigned" if vid else "new", vid,
                 location_node, now, now),
            )
            request_id = int(cur.lastrowid)
        return self.get_help_request(request_id)  # type: ignore[return-value]

    def get_help_request(self, request_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT h.*, v.name AS volunteer_name, v.phone AS volunteer_phone,
                       v.zone AS volunteer_zone, n.name AS location_name, n.floor AS location_floor
                FROM help_requests h
                LEFT JOIN volunteers v ON v.id = h.volunteer_id
                LEFT JOIN navigation_nodes n ON n.id = h.location_node
                WHERE h.id = ?
                """,
                (request_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_help_requests(self, status: Optional[str] = None,
                           limit: int = 50) -> List[Dict[str, Any]]:
        sql = """
            SELECT h.*, v.name AS volunteer_name, v.phone AS volunteer_phone,
                   v.zone AS volunteer_zone
            FROM help_requests h
            LEFT JOIN volunteers v ON v.id = h.volunteer_id
        """
        args: List[Any] = []
        if status:
            sql += " WHERE h.status = ?"
            args.append(status)
        sql += " ORDER BY h.id DESC LIMIT ?"
        args.append(limit)
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, args).fetchall()]

    def update_help_request(self, request_id: int, status: Optional[str] = None,
                            rating: Optional[int] = None) -> Optional[Dict[str, Any]]:
        if status is not None and status not in HELP_STATUSES:
            raise ValueError(f"Недопустимый статус: {status}")
        if rating is not None and not 1 <= rating <= 5:
            raise ValueError(f"Недопустимая оценка: {rating}")
        with self._connect() as conn:
            if status is not None:
                cur = conn.execute(
                    "UPDATE help_requests SET status = ?, updated_at = ? WHERE id = ?",
                    (status, utc_now(), request_id),
                )
            if rating is not None:
                cur = conn.execute(
                    "UPDATE help_requests SET rating = ?, updated_at = ? WHERE id = ?",
                    (rating, utc_now(), request_id),
                )
        if status is None and rating is None:
            return self.get_help_request(request_id)
        if cur.rowcount == 0:
            return None
        return self.get_help_request(request_id)

    # ---------- отзывы с сайта ----------
    def add_feedback(self, name: str, text: str, rating: int) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO feedback (name, text, rating, created_at) VALUES (?, ?, ?, ?)",
                (name, text, rating, utc_now()),
            )
            return int(cur.lastrowid)

    def list_feedback(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, text, rating, created_at FROM feedback "
                "ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    # ---------- подбор попутчиков ----------
    def request_buddy(self, data: Dict[str, Any]) -> Dict[str, Any]:
        from .matching import compatibility, minutes

        if not data.get("consent"):
            raise ValueError("Для поиска нужно согласие на подбор попутчика")
        pace = data.get("pace") or "slow"
        if pace not in ("fast", "slow", "aid"):
            raise ValueError("Неизвестный темп ходьбы")
        now = utc_now()
        with self._connect() as conn:
            if data.get("flight_id"):
                flight = conn.execute("SELECT * FROM flights WHERE id = ?", (data["flight_id"],)).fetchone()
            else:
                flight = conn.execute(
                    "SELECT * FROM flights WHERE number = ? COLLATE NOCASE ORDER BY dep_at LIMIT 1",
                    (data.get("flight_number"),),
                ).fetchone()
            if flight is None:
                raise ValueError("Сначала выберите рейс")
            arrival = data.get("arrival_time")
            if not arrival:
                board = minutes(flight["board_at"][11:16])
                arrival = f"{max(0, board - 60) // 60:02d}:{max(0, board - 60) % 60:02d}"
            meeting_node = data.get("meeting_node") or "cafe_1"
            values = (data["session_id"], flight["id"], data.get("display_name") or "Пассажир",
                      pace, data.get("language") or "ru", arrival, meeting_node, now, now)
            conn.execute(
                """INSERT INTO buddy_profiles
                   (session_id, flight_id, display_name, pace, language, arrival_time,
                    meeting_node, consent, active, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)
                   ON CONFLICT(session_id) DO UPDATE SET flight_id=excluded.flight_id,
                   display_name=excluded.display_name, pace=excluded.pace,
                   language=excluded.language, arrival_time=excluded.arrival_time,
                   meeting_node=excluded.meeting_node, consent=1, active=1, updated_at=excluded.updated_at""",
                values,
            )
            requester = conn.execute(
                "SELECT * FROM buddy_profiles WHERE session_id = ?", (data["session_id"],)
            ).fetchone()
            request = dict(requester)
            request["flight_number"] = flight["number"]
            accepted = conn.execute(
                "SELECT id FROM buddy_matches WHERE requester_id = ? AND status = 'accepted' ORDER BY id DESC LIMIT 1",
                (requester["id"],),
            ).fetchone()
            if accepted:
                return {"status": "matched", "match": self._buddy_match_out(accepted["id"])}
            candidates = conn.execute(
                """SELECT p.*, f.number AS flight_number FROM buddy_profiles p
                   JOIN flights f ON f.id = p.flight_id
                   WHERE p.flight_id = ? AND p.session_id != ? AND p.active = 1 AND p.consent = 1""",
                (flight["id"], data["session_id"]),
            ).fetchall()
            scored = []
            for row in candidates:
                result = compatibility(request, dict(row))
                if result and result["score"] >= 70:
                    scored.append((result["score"], row["id"], row, result["reasons"]))
            scored.sort(key=lambda item: (-item[0], item[1]))
            conn.execute(
                "UPDATE buddy_matches SET status = 'cancelled', updated_at = ? WHERE requester_id = ? AND status = 'pending'",
                (now, requester["id"]),
            )
            if not scored:
                return {"status": "searching", "match": None}
            score, _, candidate, reasons = scored[0]
            conn.execute(
                """INSERT INTO buddy_matches
                   (requester_id, candidate_id, flight_id, score, reasons_json,
                    status, meeting_node, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, 'pending', ?, ?, ?)
                   ON CONFLICT(requester_id, candidate_id) DO UPDATE SET score=excluded.score,
                   reasons_json=excluded.reasons_json, status='pending',
                   meeting_node=excluded.meeting_node, updated_at=excluded.updated_at""",
                (requester["id"], candidate["id"], flight["id"], score,
                 json.dumps(reasons, ensure_ascii=False), meeting_node, now, now),
            )
            match_id = conn.execute(
                "SELECT id FROM buddy_matches WHERE requester_id = ? AND candidate_id = ?",
                (requester["id"], candidate["id"]),
            ).fetchone()[0]
        return {"status": "matched", "match": self._buddy_match_out(match_id)}

    def _buddy_match_out(self, match_id: int) -> Dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                """SELECT m.id, m.score, m.reasons_json, m.status, m.flight_id,
                          c.display_name, f.number AS flight_number,
                          n.id AS meeting_node, n.name AS meeting_name, n.floor AS meeting_floor
                   FROM buddy_matches m
                   JOIN buddy_profiles c ON c.id = m.candidate_id
                   JOIN flights f ON f.id = m.flight_id
                   JOIN navigation_nodes n ON n.id = m.meeting_node
                   WHERE m.id = ?""",
                (match_id,),
            ).fetchone()
        result = dict(row)
        result["reasons"] = json.loads(result.pop("reasons_json"))
        return result

    def update_buddy_match(self, match_id: int, session_id: str, status: str) -> Dict[str, Any]:
        if status not in ("accepted", "declined", "cancelled"):
            raise ValueError("Недопустимый статус предложения")
        with self._connect() as conn:
            row = conn.execute(
                """SELECT r.session_id AS requester_session, c.session_id AS candidate_session
                   FROM buddy_matches m JOIN buddy_profiles r ON r.id = m.requester_id
                   JOIN buddy_profiles c ON c.id = m.candidate_id WHERE m.id = ?""",
                (match_id,),
            ).fetchone()
            if row is None:
                raise ValueError("Предложение не найдено")
            if status in ("accepted", "declined") and session_id != row["candidate_session"]:
                raise ValueError("Принять или отклонить может только кандидат")
            if status == "cancelled" and session_id not in (row["requester_session"], row["candidate_session"]):
                raise ValueError("Нет доступа к этому предложению")
            conn.execute(
                "UPDATE buddy_matches SET status = ?, updated_at = ? WHERE id = ?",
                (status, utc_now(), match_id),
            )
        return self._buddy_match_out(match_id)

    def cancel_buddy(self, session_id: str) -> Dict[str, Any]:
        now = utc_now()
        with self._connect() as conn:
            profile = conn.execute(
                "SELECT id FROM buddy_profiles WHERE session_id = ?", (session_id,)
            ).fetchone()
            if profile:
                conn.execute(
                    "UPDATE buddy_profiles SET active = 0, updated_at = ? WHERE id = ?",
                    (now, profile["id"]),
                )
                conn.execute(
                    """UPDATE buddy_matches SET status = 'cancelled', updated_at = ?
                       WHERE status IN ('pending', 'accepted') AND (requester_id = ? OR candidate_id = ?)""",
                    (now, profile["id"], profile["id"]),
                )
        return {"status": "cancelled"}

    # ---------- статистика для сайта ----------
    def stats(self) -> Dict[str, Any]:
        today = utc_now()[:10]
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            active_today = conn.execute(
                "SELECT COUNT(*) FROM sessions WHERE updated_at >= ?", (today,)
            ).fetchone()[0]
            fb = conn.execute(
                "SELECT COUNT(*), COALESCE(AVG(rating), 0) FROM feedback"
            ).fetchone()
            help_requests = conn.execute(
                "SELECT COUNT(*) FROM events WHERE kind IN ({})".format(
                    ", ".join("?" for _ in HELP_EVENTS)),
                HELP_EVENTS,
            ).fetchone()[0]
            help_open = conn.execute(
                "SELECT COUNT(*) FROM help_requests WHERE status IN ('new', 'assigned')"
            ).fetchone()[0]
            volunteers_active = conn.execute(
                "SELECT COUNT(*) FROM volunteers WHERE active = 1"
            ).fetchone()[0]
            passengers = conn.execute("SELECT COUNT(*) FROM passengers").fetchone()[0]
            flights_today = conn.execute(
                "SELECT COUNT(*) FROM flights WHERE dep_at LIKE ?", (f"{today}%",)
            ).fetchone()[0]
            last = conn.execute("SELECT MAX(updated_at) FROM sessions").fetchone()[0]
        return {
            "sessions_total": total,
            "sessions_today": active_today,
            "feedback_count": fb[0],
            "rating_avg": round(float(fb[1]), 1),
            "help_requests": help_requests,
            "help_open": help_open,
            "volunteers_active": volunteers_active,
            "passengers": passengers,
            "flights_today": flights_today,
            "last_activity": last,
        }
