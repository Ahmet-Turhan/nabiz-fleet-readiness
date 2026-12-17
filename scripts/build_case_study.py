"""Bir sayfalık vaka çalışmasını (EN ve TR) HTML'den PDF'e üretir: python scripts/build_case_study.py

Sayılar README ve docs/ raporlarındaki doğrulanmış sonuçlardır; burada elle kopyalanır, bu yüzden
tests/test_case_study.py README ile tutarlılığı kontrol eder. PDF için yerel Chrome/Edge (headless) kullanılır.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "case-study"
LOGO = (ROOT / "docs" / "brand" / "nabiz-mark-dark.svg").read_text(encoding="utf-8")
REPO = "github.com/Ahmet-Turhan/nabiz-fleet-readiness"

# doğrulanmış sonuçlar (README "Results" ile aynı)
RESULTS = {
    "rmse": "8.2", "rmse_base": "13.5", "rmse_eol": "3.9", "cover_eol": "94", "f1": "0.78",
    "caught": "96.1", "late": "0.9", "lead_fc": "6.8", "early": "42",
    "mc_stress": "84.6 → 88.5", "cost_stress": "10", "assist_groq": "28", "assist_local": "25",
}

TEXT = {
    "en": {
        "lang": "en", "title": "Case study", "sub": "Fleet Health &amp; Readiness Digital Twin",
        "by": "Ahmet Turhan, Management Information Systems student · December 2026",
        "problem_h": "Problem",
        "problem": "An unexpected engine failure grounds an aircraft, cancels a mission and leaves the maintenance team "
                   "waiting for the right part. Planners need to know which engines to pull, when, and with which kits, "
                   "under limited hangar bays and spare engines.",
        "built_h": "What I built",
        "built": [
            "A remaining-life model that gives an <b>80 % interval</b>, not a single number; decisions use the conservative lower bound.",
            "Explanations in sensor language (SHAP) and a <b>fault-module diagnosis</b> from sensor data only.",
            "A simulated fleet (3 bases, 34 aircraft, 90 engines) replaying real N-CMAPSS trajectories for a year.",
            "A <b>removal planner</b> under bay, spare-engine and kit limits, compared with a rule-based plan.",
            "An operations UI (EN/TR, mobile, installable), work orders, a daily briefing, a Power BI report and a read-only assistant.",
        ],
        "tools_h": "Methods and tools",
        "tools": "Python, pandas, XGBoost (quantile regression + conformal calibration), SHAP, PyTorch (LSTM comparison), "
                 "SimPy, OR-Tools CP-SAT, SQL Server, FastAPI, React + TypeScript, Power BI, Docker Compose, GitHub Actions; "
                 "assistant over the same API with Groq or a local Ollama model.",
        "res_h": "Results (test data, out-of-fold over 90 engines)",
        "res": [
            ("Remaining-life error (RMSE, flights)", "{rmse} (age baseline {rmse_base}); {rmse_eol} near end of life"),
            ("80 % interval coverage near end of life", "{cover_eol} %"),
            ("Fault-module diagnosis, macro-F1 (7 modes)", "{f1}"),
            ("Engines a week from removal already Critical", "{caught} % (late: {late} %)"),
            ("Warning time, first Critical flag to removal", "{lead_fc} flights, about 30 days"),
            ("Early alarms", "{early} per 1,000 flights"),
            ("MC rate under heaviest stress, rule → recommended", "{mc_stress} %, cost −{cost_stress} %"),
            ("Assistant, 30 test questions right", "Groq {assist_groq}, local model {assist_local}"),
        ],
        "value": "The diagnosis model creates operational value: ordering the kit for the predicted fault before removal "
                 "roughly halves kit waiting time and keeps more aircraft mission capable when logistics are stressed.",
        "lim_h": "Limits",
        "lim": "Simulated commercial-engine data (NASA N-CMAPSS) and a simulated fleet; no real or military data. "
               "Engine lives are short (48 to 100 flights), the MC rate counts engine causes only, costs are relative units, "
               "and 90 engines is a small sample.",
        "links_h": "Links",
        "links": f"Code, setup and full reports: <b>{REPO}</b><br>Demo video (about 6 min): linked at the top of the README.",
    },
    "tr": {
        "lang": "tr", "title": "Vaka çalışması", "sub": "Filo Sağlık ve Hazırlık Merkezi",
        "by": "Ahmet Turhan, Yönetim Bilişim Sistemleri öğrencisi · Aralık 2026",
        "problem_h": "Problem",
        "problem": "Beklenmedik bir motor arızası uçağı yerde bırakır, görevi iptal ettirir ve bakım ekibini doğru parçayı "
                   "beklemeye zorlar. Planlamacılar, sınırlı hangar ve yedek motorla hangi motorun ne zaman ve hangi kitle "
                   "sökülmesi gerektiğini bilmek zorundadır.",
        "built_h": "Ne yaptım",
        "built": [
            "Tek sayı değil, <b>%80 aralık</b> veren bir kalan ömür modeli; kararlar temkinli alt sınırı kullanır.",
            "Sensör diliyle açıklamalar (SHAP) ve yalnızca sensörlerden <b>arızalı modül teşhisi</b>.",
            "Gerçek N-CMAPSS motor geçmişlerini bir yıl boyunca oynatan simüle filo (3 üs, 34 uçak, 90 motor).",
            "Hangar, yedek motor ve kit sınırları altında <b>söküm planlayıcı</b>; kural tabanlı planla karşılaştırmalı.",
            "Operasyon arayüzü (EN/TR, mobil, yüklenebilir), iş emirleri, günlük brifing, Power BI raporu ve salt okunur asistan.",
        ],
        "tools_h": "Yöntem ve araçlar",
        "tools": "Python, pandas, XGBoost (kantil regresyon + konformal kalibrasyon), SHAP, PyTorch (LSTM karşılaştırması), "
                 "SimPy, OR-Tools CP-SAT, SQL Server, FastAPI, React + TypeScript, Power BI, Docker Compose, GitHub Actions; "
                 "asistan aynı API üzerinden Groq veya yerel Ollama modeliyle çalışır.",
        "res_h": "Sonuçlar (test verisi, 90 motor üzerinde çapraz doğrulama)",
        "res": [
            ("Kalan ömür hatası (RMSE, uçuş)", "{rmse} (yaşa dayalı temel {rmse_base}); ömür sonunda {rmse_eol}"),
            ("Ömür sonunda %80 aralığın tutma oranı", "%{cover_eol}"),
            ("Arızalı modül teşhisi, makro-F1 (7 mod)", "{f1}"),
            ("Sökümüne bir hafta kalan motorlardan kritik işaretli", "%{caught} (geç: %{late})"),
            ("Uyarı süresi, ilk kritik işaretten söküme", "{lead_fc} uçuş, yaklaşık 30 gün"),
            ("Erken alarm", "1.000 uçuşta {early}"),
            ("En ağır streste göreve hazır oranı, kural → önerilen", "%{mc_stress}, maliyet −%{cost_stress}"),
            ("Asistan, 30 test sorusunda doğru", "Groq {assist_groq}, yerel model {assist_local}"),
        ],
        "value": "Teşhis modeli operasyonel değere dönüşüyor: tahmin edilen arızanın kitini sökümden önce sipariş etmek kit "
                 "beklemesini yaklaşık yarıya indiriyor ve lojistik zorlandığında daha çok uçağı göreve hazır tutuyor.",
        "lim_h": "Sınırlar",
        "lim": "Simüle ticari motor verisi (NASA N-CMAPSS) ve simüle filo; gerçek veya askeri veri yok. Motor ömürleri kısa "
               "(48–100 uçuş), göreve hazır oranı yalnızca motor kaynaklı nedenleri sayar, maliyetler göreli birimdir ve "
               "90 motor küçük bir örneklemdir.",
        "links_h": "Bağlantılar",
        "links": f"Kod, kurulum ve raporlar: <b>{REPO}</b><br>Demo videosu (yaklaşık 6 dk): README'nin başında.",
    },
}

CSS = """
@page { size: A4 portrait; margin: 0; }
* { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin: 0; font: 9.5pt/1.4 "Segoe UI", "Helvetica Neue", Arial, sans-serif; color: #1B2433; }
.head { background: #0B1220; color: #E6EDF7; padding: 10mm 14mm 7mm; display: flex; gap: 7mm; align-items: center; }
.head svg { width: 22mm; height: 22mm; flex: none; }
.head h1 { margin: 0; font: 700 24pt/1 "Space Grotesk", "Segoe UI", Arial, sans-serif; letter-spacing: 0.08em; }
.head .sub { margin: 2mm 0 0; font-size: 12pt; }
.head .kind { color: #2DD4BF; font-size: 10pt; margin: 0 0 1.5mm; }
.head .by { margin: 2mm 0 0; color: #9DAAC0; font-size: 9pt; }
main { padding: 4mm 14mm 0; display: grid; grid-template-columns: 1fr 1fr; gap: 0 9mm; }
h2 { font-size: 10.5pt; margin: 3.5mm 0 1.2mm; color: #0F9488; }
p, ul { margin: 0 0 2mm; }
ul { padding-left: 4.5mm; }
li { margin-bottom: 1mm; }
.full { grid-column: 1 / -1; }
table { width: 100%; border-collapse: collapse; font-size: 9.5pt; }
td { padding: 1.3mm 0; border-bottom: 0.3mm solid #D5DCE6; vertical-align: top; }
td:last-child { text-align: right; font-weight: 600; white-space: nowrap; padding-left: 4mm; }
.value { background: #E8F7F5; border-left: 1mm solid #0F9488; padding: 2.5mm 3.5mm; margin: 3mm 0 1mm; }
.foot { margin: 3mm 14mm 0; padding-top: 2.5mm; border-top: 0.3mm solid #D5DCE6; color: #5B6678; font-size: 8pt; }
"""


def html(t: dict) -> str:
    # Türkçede ondalık ayıracı virgül
    nums = {k: v.replace(".", ",") for k, v in RESULTS.items()} if t["lang"] == "tr" else RESULTS
    res = "".join(f"<tr><td>{k}</td><td>{v.format(**nums)}</td></tr>" for k, v in t["res"])
    built = "".join(f"<li>{x}</li>" for x in t["built"])
    return f"""<!doctype html><html lang="{t['lang']}"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@700&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body>
<div class="head">{LOGO}<div><p class="kind">{t['title']}</p><h1>NABIZ</h1><p class="sub">{t['sub']}</p><p class="by">{t['by']}</p></div></div>
<main>
<section><h2>{t['problem_h']}</h2><p>{t['problem']}</p></section>
<section><h2>{t['built_h']}</h2><ul>{built}</ul></section>
<section class="full"><h2>{t['res_h']}</h2><table>{res}</table><p class="value">{t['value']}</p></section>
<section><h2>{t['tools_h']}</h2><p>{t['tools']}</p></section>
<section><h2>{t['lim_h']}</h2><p>{t['lim']}</p></section>
<section class="full"><h2>{t['links_h']}</h2><p>{t['links']}</p></section>
</main>
<p class="foot">NABIZ v1.4 · Engine data: NASA N-CMAPSS (CC0 1.0), simulated · {REPO}</p>
</body></html>"""


def browser() -> str:
    for c in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              shutil.which("chrome") or "", shutil.which("chromium") or "", shutil.which("google-chrome") or ""):
        if c and Path(c).exists():
            return c
    sys.exit("Chrome or Edge not found")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    exe = browser()
    tmp = Path(tempfile.mkdtemp())  # ara HTML repoya girmez
    for lang, t in TEXT.items():
        src = tmp / f"nabiz-case-study-{lang}.html"
        src.write_text(html(t), encoding="utf-8")
        pdf = OUT / f"nabiz-case-study-{lang}.pdf"
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--virtual-time-budget=8000",
                        f"--print-to-pdf={pdf}", src.as_uri()], check=True, capture_output=True)
        print(pdf.relative_to(ROOT))


if __name__ == "__main__":
    main()
