"""Mevcut veritabanına motor seri numaralarını ekler (D-061). Tekrar çalıştırmak güvenli.
Yeni kurulumda gerekmez: schema.sql ve build_fleet.py sütunu zaten oluşturur.
Kullanım: python scripts/add_engine_serials.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sqlalchemy import text  # noqa: E402

from nabiz.db.connection import get_engine  # noqa: E402
from nabiz.fleet import generate  # noqa: E402


def main() -> None:
    engine = generate.build()["engine"][["engine_id", "serial_number"]]
    with get_engine().begin() as c:
        if c.execute(text("SELECT COL_LENGTH('dbo.engine', 'serial_number')")).scalar() is None:
            c.execute(text("ALTER TABLE dbo.engine ADD serial_number VARCHAR(16) NULL"))
        c.execute(text("UPDATE dbo.engine SET serial_number = :s WHERE engine_id = :e"),
                  [{"s": r.serial_number, "e": r.engine_id} for r in engine.itertuples()])
        missing = c.execute(text("SELECT COUNT(*) FROM dbo.engine WHERE serial_number IS NULL")).scalar()
        if missing:
            raise SystemExit(f"{missing} engines without serial number (fleet config changed?)")
        c.execute(text("ALTER TABLE dbo.engine ALTER COLUMN serial_number VARCHAR(16) NOT NULL"))
        if not c.execute(text("SELECT 1 FROM sys.objects WHERE name = 'uq_engine_serial'")).scalar():
            c.execute(text("ALTER TABLE dbo.engine ADD CONSTRAINT uq_engine_serial UNIQUE (serial_number)"))
    print(f"serial numbers set for {len(engine)} engines")


if __name__ == "__main__":
    main()
