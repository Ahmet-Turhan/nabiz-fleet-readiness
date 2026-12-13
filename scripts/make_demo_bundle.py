"""Demo veri paketini üretir (GitHub Release'e eklenir, D-057): dist/nabiz-demo-data.zip
İçerik: işlenmiş uçuş özetleri + model ve simülasyon çıktıları (CSV). Ham N-CMAPSS (28 GB) ve model dosyaları yok.
Proje köküne açılınca data/processed/ ve artifacts/ klasörlerine yerleşir. Kullanım: python scripts/make_demo_bundle.py
"""
import hashlib
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from docker_init import REQUIRED  # noqa: E402

EXTRA = ["artifacts/metrics.json", "artifacts/folds.csv"]   # raporlardaki metriklerin kaynağı (şeffaflık)
NOTICE = """NABIZ demo data bundle
- data/processed/flights.csv: per-flight features derived from NASA N-CMAPSS (CC0 1.0), simulated commercial turbofan data.
- artifacts/*.csv: out-of-fold model predictions and simulation results produced by this project. Simulated, not real.
Unzip into the project root. Rebuild from raw data: see README, "Rebuild from raw data".
"""

out = ROOT / "dist" / "nabiz-demo-data.zip"
out.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in REQUIRED + EXTRA:
        z.write(ROOT / f, f)
    z.writestr("DATA_NOTICE.txt", NOTICE)
print(out, f"{out.stat().st_size / 1e6:.1f} MB", "sha256", hashlib.sha256(out.read_bytes()).hexdigest())
