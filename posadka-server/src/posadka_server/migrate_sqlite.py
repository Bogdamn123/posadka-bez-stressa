"""Одноразовый перенос прежней SQLite-базы в пустую PostgreSQL."""
from __future__ import annotations

import argparse
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from psycopg import sql

from .db import SCHEMA, Database, database_url


def migrate(path: Path, dsn: str) -> dict[str, int]:
    # Открываем исходник только для чтения и переносим согласованный снимок.
    path = path.resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source:
        source.execute("BEGIN")
        tables = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if not {"flights", "tickets", "sessions"} <= tables:
            raise ValueError("Файл не похож на базу «Посадка без стресса»")

        db = Database(dsn, seed=False)
        ordered = re.findall(r"CREATE TABLE IF NOT EXISTS (\w+) \(", SCHEMA)
        counts = {}
        with db.connect() as target:
            target.execute("SELECT pg_advisory_xact_lock(7100, 1)")
            target.execute(sql.SQL("LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE").format(
                sql.SQL(", ").join(map(sql.Identifier, ordered))
            ))
            for table in ordered:
                ident = sql.Identifier(table)
                if target.execute(sql.SQL("SELECT 1 FROM {} LIMIT 1").format(ident)).fetchone():
                    raise ValueError("Для переноса нужна пустая PostgreSQL. Данные не изменены.")
                if table not in tables:
                    continue

                old_columns = {row[1] for row in source.execute(f'PRAGMA table_info("{table}")')}
                target_columns = target.execute(
                    """SELECT attname, attidentity FROM pg_attribute
                       WHERE attrelid = %s::regclass AND attnum > 0 AND NOT attisdropped ORDER BY attnum""",
                    (table,),
                ).fetchall()
                columns = [row["attname"] for row in target_columns if row["attname"] in old_columns]
                if not columns:
                    raise ValueError(f"Таблица {table} не содержит знакомых полей")
                # Имена колонок ограничены определённой сервером схемой PostgreSQL.
                fields = ", ".join(f'"{column}"' for column in columns)
                with target.cursor().copy(sql.SQL("COPY {} ({}) FROM STDIN").format(
                    ident, sql.SQL(", ").join(map(sql.Identifier, columns))
                )) as copy:
                    count = 0
                    for row in source.execute(f'SELECT {fields} FROM "{table}"'):
                        copy.write_row(row)
                        count += 1
                counts[table] = count
                if count and any(row["attname"] == "id" and row["attidentity"] for row in target_columns):
                    target.execute(sql.SQL(
                        "SELECT setval(pg_get_serial_sequence(%s, 'id'), GREATEST(MAX(id), 1)) FROM {}"
                    ).format(ident), (table,))

        return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Перенести данные из SQLite в PostgreSQL")
    parser.add_argument("sqlite_file", type=Path)
    args = parser.parse_args()
    for table, count in migrate(args.sqlite_file, database_url()).items():
        print(f"{table}: {count}")


if __name__ == "__main__":
    main()
