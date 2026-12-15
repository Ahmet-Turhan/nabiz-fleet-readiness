"""Docker kurulumu: veritabanını demo veri paketinden doldurur (tek seferlik, tekrar çalıştırmak güvenli).
1. SQL Server hazır olana kadar bekler.
2. Veri yoksa: sanal filo (build_fleet.py) + simülasyon sonuçları (load_simulation.py).
3. Power BI view'larını kurar.
Kullanım (compose içinden): python scripts/docker_init.py
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sqlalchemy import text  # noqa: E402

from nabiz import config  # noqa: E402
from nabiz.db import load  # noqa: E402
from nabiz.db.connection import get_engine  # noqa: E402

# Demo paketinde olması gereken dosyalar (README: "Demo data bundle")
REQUIRED = ["data/processed/flights.csv", "artifacts/oof_predictions.csv", "artifacts/oof_shap_top5.csv",
            "artifacts/scenario_results.csv", "artifacts/service_level_results.csv"]


def wait_for_db(timeout_s: int = 180) -> None:
    t0 = time.time()
    while True:
        try:
            with get_engine("master").connect() as c:
                c.execute(text("SELECT 1"))
            return
        except Exception as e:  # noqa: BLE001  (sunucu açılıyor; tekrar dene)
            if time.time() - t0 > timeout_s:
                raise SystemExit(f"SQL Server not reachable: {e}") from e
            time.sleep(3)


def already_loaded() -> bool:
    """Simülasyon tabloları dolu ve güncel şemada mı? v1.0 kurulumunda kpi_daily.nmcm yoktur (v1.1, D-066): yeniden yüklenir."""
    with get_engine().connect() as c:
        exists = c.execute(text("SELECT OBJECT_ID('dbo.scenario_run')")).scalar()
        current = c.execute(text("SELECT COL_LENGTH('dbo.kpi_daily', 'nmcm')")).scalar() is not None
        return bool(exists) and current and c.execute(text("SELECT COUNT(*) FROM dbo.scenario_run")).scalar() > 0


def run(script: str) -> None:
    print(f"--> {script}", flush=True)
    subprocess.run([sys.executable, str(ROOT / "scripts" / script)], check=True)


def main() -> None:
    missing = [f for f in REQUIRED if not config.path(f).exists()]
    if missing:
        raise SystemExit("Demo data bundle missing (see README, Quick start): " + ", ".join(missing))
    wait_for_db()
    load.create_database()
    if already_loaded():
        print("Database already loaded, skipping fleet and simulation.", flush=True)
    else:
        run("build_fleet.py")
        run("load_simulation.py")
    run("add_engine_serials.py")      # eski kurulumlar için; yeni kurulumda değişiklik yapmaz
    load.apply_schema(load.WORK_ORDERS)  # v1.2 iş emri tabloları; yoksa oluşturur (v1.1'den yükseltme dahil)
    load.apply_schema(config.path("src/nabiz/db/schema_powerbi.sql"))
    print("Init done.", flush=True)


if __name__ == "__main__":
    main()
