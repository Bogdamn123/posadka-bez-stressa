"""Подбор, приглашения и уведомления для зарегистрированных пассажиров."""
from __future__ import annotations

import json

from .db import Database, utc_now
from .matching import compatibility, minutes


class Buddies:
    def __init__(self, db: Database) -> None:
        self.db = db

    @staticmethod
    def _profile(conn, account_id: int):
        return conn.execute(
            """SELECT p.*, f.number AS flight_number, f.dep_at
               FROM buddy_profiles p JOIN flights f ON f.id = p.flight_id
               WHERE p.account_id = %s AND p.active = 1 AND p.consent = 1""",
            (account_id,),
        ).fetchone()

    @staticmethod
    def _match(conn, profile_id: int):
        row = conn.execute(
            """SELECT m.id, m.status, m.score, m.reasons_json, m.requester_id = %(profile)s AS outgoing,
                      CASE WHEN m.requester_id = %(profile)s THEN c.display_name
                           ELSE r.display_name END AS display_name,
                      f.number AS flight_number, n.name AS meeting_name, n.floor AS meeting_floor,
                      m.meeting_time
               FROM buddy_matches m JOIN buddy_profiles r ON r.id = m.requester_id
               JOIN buddy_profiles c ON c.id = m.candidate_id JOIN flights f ON f.id = m.flight_id
               JOIN navigation_nodes n ON n.id = m.meeting_node
               WHERE (m.requester_id = %(profile)s OR m.candidate_id = %(profile)s)
                 AND m.status IN ('pending', 'accepted') ORDER BY m.id DESC LIMIT 1""",
            {"profile": profile_id},
        ).fetchone()
        if row:
            row["reasons"] = json.loads(row.pop("reasons_json"))
        return row

    @staticmethod
    def _candidate(conn, profile: dict, candidate_id: int | None = None):
        rows = conn.execute(
            """SELECT p.*, %(number)s AS flight_number
               FROM buddy_profiles p WHERE p.flight_id = %(flight)s AND p.id <> %(profile)s
                 AND p.account_id IS NOT NULL AND p.active = 1 AND p.consent = 1
                 AND (%(candidate)s::integer IS NULL OR p.id = %(candidate)s)
                 AND NOT EXISTS (
                   SELECT 1 FROM buddy_matches m WHERE p.id IN (m.requester_id, m.candidate_id)
                     AND (m.status IN ('pending', 'accepted') OR
                          (m.flight_id = p.flight_id AND %(profile)s IN (m.requester_id, m.candidate_id)))
                 ) ORDER BY p.id""",
            {"number": profile["flight_number"], "flight": profile["flight_id"],
             "profile": profile["id"], "candidate": candidate_id},
        )
        best = None
        for row in rows:
            result = compatibility(profile, row)
            if result and result["score"] >= 70 and (best is None or result["score"] > best["score"]):
                best = {"id": row["id"], "display_name": row["display_name"],
                        "arrival_time": row["arrival_time"], **result}
        return best

    def _view(self, conn, account_id: int) -> dict:
        profile = self._profile(conn, account_id)
        match = self._match(conn, profile["id"]) if profile else None
        candidate = self._candidate(conn, profile) if profile and not match else None
        notifications = conn.execute(
            """SELECT a.id, a.kind, a.match_id,
                      CASE WHEN a.kind = 'invite' THEN r.display_name ELSE c.display_name END AS display_name
               FROM buddy_notifications a JOIN buddy_matches m ON m.id = a.match_id
               JOIN buddy_profiles r ON r.id = m.requester_id JOIN buddy_profiles c ON c.id = m.candidate_id
               WHERE a.account_id = %s AND a.read_at IS NULL ORDER BY a.id""",
            (account_id,),
        ).fetchall()
        return {"active": bool(profile), "flight_number": profile["flight_number"] if profile else None,
                "match": match, "candidate": candidate, "notifications": notifications}

    def view(self, account_id: int) -> dict:
        with self.db.connect() as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            return self._view(conn, account_id)

    def search(self, account: dict, flight_id: int, pace: str, consent: bool,
               arrival_time: str | None) -> dict:
        if not consent:
            raise ValueError("Подтвердите согласие на подбор попутчика")
        if pace not in ("fast", "slow", "aid"):
            raise ValueError("Выберите темп ходьбы")
        if arrival_time:
            try:
                hours, mins = map(int, arrival_time.split(":"))
            except ValueError:
                raise ValueError("Введите время в формате ЧЧ:ММ")
            if not (0 <= hours < 24 and 0 <= mins < 60):
                raise ValueError("Введите время в формате ЧЧ:ММ")
            arrival_time = f"{hours:02d}:{mins:02d}"
        with self.db.connect() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(7100, 3)")
            profile = self._profile(conn, account["id"])
            if profile and profile["flight_id"] != flight_id:
                self._cancel(conn, profile["id"])
            elif profile and self._match(conn, profile["id"]):
                return self._view(conn, account["id"])
            flight = conn.execute("SELECT board_at FROM flights WHERE id = %s", (flight_id,)).fetchone()
            if flight is None:
                raise ValueError("Выберите рейс")
            if not arrival_time:
                arrival = max(0, minutes(flight["board_at"][11:16]) - 60)
                arrival_time = f"{arrival // 60:02d}:{arrival % 60:02d}"
            now = utc_now()
            conn.execute(
                """INSERT INTO buddy_profiles
                     (session_id, account_id, flight_id, display_name, pace, arrival_time,
                      meeting_node, consent, created_at, updated_at)
                   VALUES (%s, %s, %s, %s, %s, %s, 'cafe_1', 1, %s, %s)
                   ON CONFLICT (account_id) DO UPDATE SET flight_id = excluded.flight_id,
                     pace = excluded.pace, arrival_time = excluded.arrival_time, active = 1,
                     consent = 1, updated_at = excluded.updated_at""",
                (f"account:{account['id']}", account["id"], flight_id,
                 account["name"].split()[0][:40], pace, arrival_time, now, now),
            )
            return self._view(conn, account["id"])

    def invite(self, account_id: int, candidate_id: int) -> dict:
        with self.db.connect() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(7100, 3)")
            profile = self._profile(conn, account_id)
            if not profile:
                raise ValueError("Сначала начните поиск попутчика")
            if self._match(conn, profile["id"]):
                return self._view(conn, account_id)
            candidate = self._candidate(conn, profile, candidate_id)
            if not candidate:
                raise ValueError("Пассажир больше недоступен. Подождите нового предложения.")
            now = utc_now()
            match = conn.execute(
                """INSERT INTO buddy_matches
                     (requester_id, candidate_id, flight_id, score, reasons_json,
                      meeting_node, meeting_time, created_at, updated_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (profile["id"], candidate_id, profile["flight_id"], candidate["score"],
                 json.dumps(candidate["reasons"], ensure_ascii=False), profile["meeting_node"],
                 max(profile["arrival_time"], candidate["arrival_time"]), now, now),
            ).fetchone()
            conn.execute(
                """INSERT INTO buddy_notifications (account_id, match_id, kind)
                   SELECT account_id, %s, 'invite' FROM buddy_profiles WHERE id = %s""",
                (match["id"], candidate_id),
            )
            return self._view(conn, account_id)

    def respond(self, account_id: int, match_id: int, status: str) -> dict:
        with self.db.connect() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(7100, 3)")
            row = conn.execute(
                """SELECT m.status, r.account_id AS requester, c.account_id AS candidate
                   FROM buddy_matches m JOIN buddy_profiles r ON r.id = m.requester_id
                   JOIN buddy_profiles c ON c.id = m.candidate_id WHERE m.id = %s""",
                (match_id,),
            ).fetchone()
            if not row or account_id not in (row["requester"], row["candidate"]):
                raise LookupError("Приглашение не найдено")
            if status not in ("accepted", "declined") or row["candidate"] != account_id:
                raise ValueError("Ответить на приглашение может только получатель")
            if row["status"] != status:
                if row["status"] != "pending":
                    raise ValueError("Приглашение уже закрыто")
                conn.execute("UPDATE buddy_matches SET status = %s, updated_at = %s WHERE id = %s",
                             (status, utc_now(), match_id))
                conn.execute(
                    "UPDATE buddy_notifications SET read_at = now() WHERE match_id = %s AND kind = 'invite'",
                    (match_id,),
                )
                if status == "accepted":
                    conn.execute(
                        "INSERT INTO buddy_notifications (account_id, match_id, kind) VALUES (%s, %s, 'accepted')",
                        (row["requester"], match_id),
                    )
            return self._view(conn, account_id)

    @staticmethod
    def _cancel(conn, profile_id: int) -> None:
        now = utc_now()
        conn.execute("UPDATE buddy_profiles SET active = 0, updated_at = %s WHERE id = %s",
                     (now, profile_id))
        conn.execute(
            """WITH closed AS (
                 UPDATE buddy_matches SET status = 'cancelled', updated_at = %s
                 WHERE status IN ('pending', 'accepted') AND %s IN (requester_id, candidate_id)
                 RETURNING id
               ) UPDATE buddy_notifications SET read_at = now()
                 WHERE match_id IN (SELECT id FROM closed) AND kind = 'invite' AND read_at IS NULL""",
            (now, profile_id),
        )

    def cancel(self, account_id: int) -> dict:
        with self.db.connect() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(7100, 3)")
            profile = self._profile(conn, account_id)
            if profile:
                self._cancel(conn, profile["id"])
            return self._view(conn, account_id)

    def read(self, account_id: int, notification_id: int) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """UPDATE buddy_notifications SET read_at = now()
                   WHERE id = %s AND account_id = %s AND read_at IS NULL""",
                (notification_id, account_id),
            )
