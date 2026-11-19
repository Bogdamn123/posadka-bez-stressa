"""Сервер БД «Посадка без стресса» (FastAPI + SQLite)."""

from .app import create_app
from .db import Database, default_db_path

__all__ = ["create_app", "Database", "default_db_path"]
