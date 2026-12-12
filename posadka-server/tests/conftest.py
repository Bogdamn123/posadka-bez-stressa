"""Изолированная схема PostgreSQL для каждого сценария API."""
from __future__ import annotations

import os
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest
from fastapi.testclient import TestClient

from posadka_server import create_app


@pytest.fixture
def postgres_dsn():
    dsn = os.environ.get("POSADKA_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Для тестов API задайте POSADKA_TEST_DATABASE_URL")
    name = f"test_{uuid4().hex}"
    identifier = sql.Identifier(name)
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(identifier))
        try:
            yield make_conninfo(dsn, options=f"-c search_path={name}")
        finally:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(identifier))


@pytest.fixture
def app(postgres_dsn, tmp_path):
    return create_app(dsn=postgres_dsn, site_dir=tmp_path / "no-site")


@pytest.fixture
def client(app):
    with TestClient(app) as client:
        yield client
