"""Şemayı oluşturur ve filo tablolarını SQL Server'a yükler."""
from __future__ import annotations

import re

import pandas as pd
from sqlalchemy import text

from nabiz import config
from nabiz.db.connection import database_name, get_engine
from nabiz.fleet.generate import TABLES

SCHEMA = config.path("src/nabiz/db/schema.sql")
WORK_ORDERS = config.path("src/nabiz/db/schema_workorders.sql")


def create_database() -> None:
    """Veritabanı yoksa oluşturur (CREATE DATABASE işlem içinde çalışamaz -> autocommit)."""
    name = database_name()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError(f"invalid database name: {name}")
    with get_engine("master").connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text(f"IF DB_ID('{name}') IS NULL CREATE DATABASE [{name}]"))


def apply_schema(path=SCHEMA) -> None:
    batches = [b.strip() for b in re.split(r"^\s*GO\s*$", path.read_text(encoding="utf-8"), flags=re.M)]
    with get_engine().begin() as c:
        for b in batches:
            if b and not all(l.strip().startswith("--") or not l.strip() for l in b.splitlines()):
                c.exec_driver_sql(b)


def load_tables(tables: dict[str, pd.DataFrame]) -> dict[str, int]:
    """Tablolar foreign key sırasıyla eklenir; hepsi tek işlemde (hata olursa hiçbiri yazılmaz)."""
    counts = {}
    with get_engine().begin() as c:
        for name in TABLES:
            tables[name].to_sql(name, c, schema="dbo", if_exists="append", index=False, chunksize=2000)
            counts[name] = int(c.execute(text(f"SELECT COUNT(*) FROM dbo.{name}")).scalar())
    return counts
