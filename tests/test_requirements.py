"""Docker API imajı requirements-api.txt ile kurulur: API'nin yüklediği kodun doğrudan import ettiği her dış paket
orada olmalı (v1.3 öncesi temiz Docker testi httpx eksikliğini yakaladı)."""
import json
import os
import re
import subprocess
import sys
import warnings
from importlib.metadata import packages_distributions, requires
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
warnings.filterwarnings("ignore", category=DeprecationWarning)


def _names(path: Path) -> set[str]:
    return {re.split(r"[=<>\[ ]", line.strip())[0].lower().replace("_", "-")
            for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")}


def test_api_image_has_every_package_the_api_imports():
    # API ayrı bir süreçte yüklenir: diğer testlerin yüklediği modüller (ör. nabiz.ml) karışmasın
    code = ("import sys, json, warnings; warnings.filterwarnings('ignore'); import nabiz.api.main; "
            "print(json.dumps([m.__file__ for m in list(sys.modules.values()) if getattr(m, '__file__', None)]))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         env={**os.environ, "PYTHONPATH": str(ROOT / "src")}).stdout
    src = ROOT / "src" / "nabiz"
    files = {Path(f) for f in json.loads(out.strip().splitlines()[-1]) if Path(f).is_relative_to(src)}
    top = set()
    for f in files:
        top |= set(re.findall(r"^(?:from|import) ([A-Za-z_]\w*)", f.read_text(encoding="utf-8"), re.M))
    dist = packages_distributions()
    needed = {d.lower().replace("_", "-") for t in top - set(sys.stdlib_module_names) - {"nabiz"} for d in dist.get(t, [t])}
    have = _names(ROOT / "requirements-api.txt")
    for d in list(have):                    # listedeki paketlerin kendi bağımlılıkları da kurulur (ör. fastapi -> pydantic)
        have |= {re.split(r"[=<>!~;\[ (]", r)[0].lower().replace("_", "-") for r in (requires(d) or []) if "extra ==" not in r}
    assert needed - have == set(), f"missing in requirements-api.txt: {sorted(needed - have)}"
    # aynı sürümler requirements.txt ile
    full = {re.split("==", line)[0].lower(): line.strip() for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines() if "==" in line}
    api = {re.split("==", line)[0].lower(): line.strip() for line in (ROOT / "requirements-api.txt").read_text(encoding="utf-8").splitlines() if "==" in line}
    assert {k: v for k, v in api.items() if full.get(k) != v} == {}
