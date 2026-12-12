"""Учетные записи пассажиров и сессии входа."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from typing import Optional

from .db import Database


def _password_hash(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt),
                          n=2**15, r=8, p=2, maxmem=64 * 1024**2).hex()


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Accounts:
    def __init__(self, db: Database) -> None:
        self.db = db

    def sign_in(self, email: str, password: str, name: Optional[str] = None) -> tuple[dict, str]:
        email = email.strip().lower()
        if name is not None:
            name = name.strip()
            if not name or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                raise ValueError("Введите имя и корректную электронную почту")
            if len(password) < 8:
                raise ValueError("Пароль должен содержать не менее 8 символов")
            salt = secrets.token_hex(16)
            stored = f"{salt}:{_password_hash(password, salt)}"

        with self.db.connect() as conn:
            if name is not None:
                row = conn.execute(
                    """INSERT INTO passenger_accounts (name, email, password_hash)
                       VALUES (%s, %s, %s) ON CONFLICT (email) DO NOTHING
                       RETURNING id, name""",
                    (name, email, stored),
                ).fetchone()
                if row is None:
                    raise FileExistsError("Эта почта уже зарегистрирована. Войдите в аккаунт.")
            else:
                row = conn.execute(
                    "SELECT id, name, password_hash FROM passenger_accounts WHERE email = %s", (email,)
                ).fetchone()
                salt, expected = row["password_hash"].split(":") if row else ("00" * 16, "00" * 64)
                if not hmac.compare_digest(_password_hash(password, salt), expected) or row is None:
                    raise PermissionError("Неверная почта или пароль")
                row.pop("password_hash")

            token = secrets.token_urlsafe(32)
            conn.execute("DELETE FROM account_sessions WHERE account_id = %s AND expires_at <= now()", (row["id"],))
            conn.execute(
                """INSERT INTO account_sessions (token_hash, account_id, expires_at)
                   VALUES (%s, %s, now() + interval '30 days')""",
                (_token_hash(token), row["id"]),
            )
            return row, token

    def get(self, token: str) -> Optional[dict]:
        if not token or len(token) > 128:
            return None
        with self.db.connect() as conn:
            return conn.execute(
                """SELECT a.id, a.name FROM account_sessions s
                   JOIN passenger_accounts a ON a.id = s.account_id
                   WHERE s.token_hash = %s AND s.expires_at > now()""",
                (_token_hash(token),),
            ).fetchone()

    def sign_out(self, token: str) -> None:
        if token and len(token) <= 128:
            with self.db.connect() as conn:
                conn.execute("DELETE FROM account_sessions WHERE token_hash = %s", (_token_hash(token),))
