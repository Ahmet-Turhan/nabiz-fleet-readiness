"""SQL Server bağlantısı. Bağlantı bilgileri .env dosyasından okunur (git'e girmez)."""
from __future__ import annotations

import os
from urllib.parse import quote_plus

from sqlalchemy import Engine, create_engine

from nabiz import config


def _env() -> dict[str, str]:
    """Basit .env okuyucu (ek paket gerektirmez); ortam değişkenleri önceliklidir."""
    vals: dict[str, str] = {}
    f = config.path(".env")
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip()
    vals.update({k: v for k, v in os.environ.items() if k.startswith("NABIZ_DB_")})
    return vals


def get_engine(database: str | None = None) -> Engine:
    """database=None -> .env'deki veritabanı; 'master' -> veritabanı oluşturma için."""
    env = _env()
    parts = [f"DRIVER={{{env.get('NABIZ_DB_DRIVER', 'ODBC Driver 18 for SQL Server')}}}",
             f"SERVER={env.get('NABIZ_DB_SERVER', 'localhost')}",
             f"DATABASE={database or env.get('NABIZ_DB_NAME', 'NABIZ')}",
             f"TrustServerCertificate={env.get('NABIZ_DB_TRUST_CERT', 'yes')}"]
    if env.get("NABIZ_DB_USER"):  # SQL girişi (ör. Docker); yoksa Windows girişi
        parts += [f"UID={env['NABIZ_DB_USER']}", f"PWD={env['NABIZ_DB_PASSWORD']}"]
    else:
        parts.append("Trusted_Connection=yes")
    url = "mssql+pyodbc:///?odbc_connect=" + quote_plus(";".join(parts))
    return create_engine(url, fast_executemany=True)


def database_name() -> str:
    return _env().get("NABIZ_DB_NAME", "NABIZ")
