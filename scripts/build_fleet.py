"""Sanal filoyu üretir, CSV'ye yazar ve SQL Server'a yükler.
Kullanım: python scripts/build_fleet.py [--no-db]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz.fleet import generate  # noqa: E402

tables = generate.build()
generate.write(tables)
print({k: len(v) for k, v in tables.items()})
if "--no-db" not in sys.argv:
    from nabiz.db import load  # noqa: E402

    load.create_database()
    load.apply_schema()
    print("loaded:", load.load_tables(tables))
    load.apply_schema(load.WORK_ORDERS)      # iş emri tabloları (boş)
