"""Power BI yönetim raporunu üretir (PBIP: TMDL model + PBIR rapor), Faz 4c.

1. SQL Server'da salt-okunur view'ları kurar (src/nabiz/db/schema_powerbi.sql).
2. Sütunları INFORMATION_SCHEMA'dan okuyup semantik modeli (tablolar, ilişkiler, DAX ölçüleri) yazar.
3. 3 sayfalık raporu iki dilde yazar (Faz 7, C4): Nabiz.Report (EN) ve Nabiz.TR.Report (TR), aynı model ve aynı görseller;
   TR raporda metinler, görsel içi alan adları (displayName) ve etiket sütunları (*_tr) Türkçedir.
İskelet (şema sürümleri, temel tema) Power BI Desktop'ta kaydedilmiş bir projeden gelir: powerbi/Nabiz.*
Yapı, kullanıcının credit-risk-analytics projesindeki tools/build_pbip.py ile aynıdır.
Power BI Desktop KAPALI olmalı. Kullanım: python scripts/build_powerbi.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nabiz import config  # noqa: E402
from nabiz.db.connection import database_name, get_engine  # noqa: E402
from nabiz.db.load import apply_schema  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PBI = ROOT / "powerbi"
SM = PBI / "Nabiz.SemanticModel" / "definition"
RPT = PBI / "Nabiz.Report"
REPORTS = {"en": RPT, "tr": PBI / "Nabiz.TR.Report"}
NS = uuid.UUID("2b7e3c1a-9d4f-4e8a-b6c2-5a1f0d9e7c33")    # sabit: aynı girdi aynı lineageTag'i verir
VISUAL_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.4.0/schema.json"
PAGE_W, PAGE_H = 1280, 720

# Açık tema: NABIZ arayüzünün kehribar (vurgu) ve soğuk mavi (ölçüm) renkleri; durum renkleri risk sınıflarıyla aynı anlamda
THEME = {
    "name": "NABIZ Light",
    "ink": {"primary": "#1C2430", "secondary": "#5A6472", "muted": "#8B94A1"},
    "surface": {"page": "#F4F5F7", "card": "#FFFFFF", "border": "#DFE3E8", "grid": "#ECEFF2"},
    "categorical": ["#2F6DB5", "#C9860E", "#2E8B6E", "#7A62C9", "#B5476E"],
    "risk": {"critical": "#C0392B", "warning": "#D69A1E", "normal": "#8FB8A6"},
    "context": "#B8C0CB",
    "font": {"family": "Segoe UI", "title": "Segoe UI Semibold"},
}

# (model tablosu, view, gizli sütunlar, sıralama {sütun: sıralama sütunu})
TABLES = [
    ("Scenario", "vw_pbi_scenario", {"scenario_id", "sort_order", "parameters"},
     {"scenario": "sort_order", "scenario_tr": "sort_order"}),
    ("Policy", "vw_pbi_policy", {"sort_order", "is_main"}, {"policy_label": "sort_order", "policy_label_tr": "sort_order"}),
    ("Base", "vw_pbi_base", set(), {}),
    ("Week", "vw_pbi_week", set(), {}),
    ("Runs", "vw_pbi_run", {"run_id", "scenario_id", "policy"}, {}),
    ("Readiness Weekly", "vw_pbi_readiness_weekly", "*", {}),
    ("Maintenance Weekly", "vw_pbi_maintenance_weekly", "*", {}),
]
RELATIONSHIPS = [
    ("Runs", "scenario_id", "Scenario", "scenario_id"),
    ("Runs", "policy", "Policy", "policy"),
    ("Readiness Weekly", "scenario_id", "Scenario", "scenario_id"),
    ("Readiness Weekly", "policy", "Policy", "policy"),
    ("Readiness Weekly", "base_id", "Base", "base_id"),
    ("Readiness Weekly", "week", "Week", "week"),
    ("Maintenance Weekly", "scenario_id", "Scenario", "scenario_id"),
    ("Maintenance Weekly", "policy", "Policy", "policy"),
    ("Maintenance Weekly", "base_id", "Base", "base_id"),
    ("Maintenance Weekly", "week", "Week", "week"),
]

FMT_PCT, FMT_PCT2, FMT_DEC, FMT_INT = "0.0%", "0.00%", "#,0.0", "#,0"
DEFAULT_SCENARIO, DEFAULT_POLICY = "baseline", "optimized"


def sel(expr: str) -> str:
    """Sayfa 1-2 ölçüleri: seçili senaryo ve politika; seçim yoksa 'Normal conditions' + 'Optimized' (varsayılan)."""
    return (f'VAR sc = SELECTEDVALUE(Scenario[Scenario Code], "{DEFAULT_SCENARIO}") '
            f'VAR pol = SELECTEDVALUE(Policy[Policy], "{DEFAULT_POLICY}") '
            f"RETURN CALCULATE({expr}, Scenario[Scenario Code] = sc, Policy[Policy] = pol)")


def per_week(column: str) -> str:
    """Haftalık ortalama sayı: (gün toplamı / koşu-gün) x üs sayısı → filo toplamı; seri üs ise tek üs."""
    return (f"DIVIDE(SUM('Readiness Weekly'[{column}]), SUM('Readiness Weekly'[Run Days])) "
            f"* DISTINCTCOUNT('Readiness Weekly'[Base ID])")


def events(event_type: str) -> str:
    return f"CALCULATE(SUM('Maintenance Weekly'[Events]), 'Maintenance Weekly'[Event Type] = \"{event_type}\")"


# (ad, DAX, format, klasör)
MEASURES = [
    # Koşu özetleri: senaryo x politika başına seed ortalaması (Runs tablosu, yıllık)
    ("Replications", "COUNTROWS(Runs)", FMT_INT, "Runs"),
    ("Detail Runs", "CALCULATE(COUNTROWS(Runs), Runs[Has Detail] = TRUE())", FMT_INT, "Runs"),
    ("Avg MC Rate", "AVERAGE(Runs[Readiness Mean])", FMT_PCT, "Runs"),
    ("Avg Shortfall Days", "AVERAGE(Runs[Shortfall Days])", FMT_DEC, "Runs"),
    ("Avg Removals", "AVERAGE(Runs[Removals])", FMT_DEC, "Runs"),
    ("Avg Unscheduled Removals", "AVERAGE(Runs[Unscheduled Removals])", FMT_DEC, "Runs"),
    ("Unscheduled Share", "DIVIDE(SUM(Runs[Unscheduled Removals]), SUM(Runs[Removals]))", FMT_PCT, "Runs"),
    ("Avg Kit Wait Days", "AVERAGE(Runs[Kit Wait Mean])", FMT_DEC, "Runs"),
    ("Avg Aircraft Down Days", "AVERAGE(Runs[Aircraft Down Days])", FMT_DEC, "Runs"),
    ("Avg Total Cost", "AVERAGE(Runs[Total Cost])", FMT_INT, "Runs"),
    # Senaryo karşılaştırması (sayfa 3): önerilen politika ile kural tabanlı, aynı seed'ler
    ("MC Rate Optimized", 'CALCULATE([Avg MC Rate], Policy[Policy] = "optimized")', FMT_PCT, "Comparison"),
    ("MC Rate Rule-based", 'CALCULATE([Avg MC Rate], Policy[Policy] = "rule_based")', FMT_PCT, "Comparison"),
    ("Cost Optimized", 'CALCULATE([Avg Total Cost], Policy[Policy] = "optimized")', FMT_INT, "Comparison"),
    ("Cost Rule-based", 'CALCULATE([Avg Total Cost], Policy[Policy] = "rule_based")', FMT_INT, "Comparison"),
    ("Cost Change vs Rule-based", "DIVIDE([Cost Optimized] - [Cost Rule-based], [Cost Rule-based])", FMT_PCT, "Comparison"),
    # Seçili senaryo (sayfa 1-2)
    ("Selected MC Rate", sel("[Avg MC Rate]"), FMT_PCT, "Selected"),
    ("Selected Shortfall Days", sel("[Avg Shortfall Days]"), FMT_DEC, "Selected"),
    ("Selected Removals", sel("[Avg Removals]"), FMT_DEC, "Selected"),
    ("Selected Unscheduled Removals", sel("[Avg Unscheduled Removals]"), FMT_DEC, "Selected"),
    ("Selected Unscheduled Share", sel("[Unscheduled Share]"), FMT_PCT, "Selected"),
    ("Selected Kit Wait Days", sel("[Avg Kit Wait Days]"), FMT_DEC, "Selected"),
    ("Selected Aircraft Down Days", sel("[Avg Aircraft Down Days]"), FMT_DEC, "Selected"),
    ("Selected Total Cost", sel("[Avg Total Cost]"), FMT_INT, "Selected"),
    ("Weekly MC Rate", sel("DIVIDE(SUM('Readiness Weekly'[Ready Aircraft Days]), "
                             "SUM('Readiness Weekly'[Assigned Aircraft Days]))"), FMT_PCT, "Weekly"),
    ("Required MC Rate", "AVERAGE(Base[Required Ready Fraction])", FMT_PCT, "Weekly"),
    ("Critical Engines", sel(per_week("Critical Engine Days")), FMT_DEC, "Weekly"),
    ("Warning Engines", sel(per_week("Warning Engine Days")), FMT_DEC, "Weekly"),
    ("Normal Engines", sel(per_week("Normal Engine Days")), FMT_DEC, "Weekly"),
    # Göreve hazır olmayan uçak, nedene göre (K11, K12): NMCM bakım, NMCS tedarik (yedek motor bekliyor)
    ("NMCM Aircraft", sel(per_week("Nmcm Aircraft Days")), FMT_DEC, "Weekly"),
    ("NMCS Aircraft", sel(per_week("Nmcs Aircraft Days")), FMT_DEC, "Weekly"),
    ("Scheduled Removals (mean)", sel(f"DIVIDE({events('scheduled_removal')}, [Detail Runs])"), FMT_DEC, "Weekly"),
    ("Unscheduled Removals (mean)", sel(f"DIVIDE({events('unscheduled_removal')}, [Detail Runs])"), FMT_DEC, "Weekly"),
    ("Kit Wait per Kit", sel("DIVIDE(CALCULATE(SUM('Maintenance Weekly'[Kit Wait Days]), "
                             "'Maintenance Weekly'[Event Type] = \"kit_issue\"), " + events("kit_issue") + ")"),
     FMT_DEC, "Weekly"),
    ("Selection Note",
     f'VAR sc = SELECTEDVALUE(Scenario[Scenario Code], "{DEFAULT_SCENARIO}") '
     f'VAR pol = SELECTEDVALUE(Policy[Policy], "{DEFAULT_POLICY}") '
     'RETURN "Showing: " & LOOKUPVALUE(Scenario[Scenario], Scenario[Scenario Code], sc) & ", " '
     '& LOOKUPVALUE(Policy[Policy Label], Policy[Policy], pol) & ". Mean of " '
     '& FORMAT(CALCULATE([Replications], Scenario[Scenario Code] = sc, Policy[Policy] = pol), "0") '
     '& " simulated replications, one year each."', None, "Selected"),
    ("Selection Note TR",
     f'VAR sc = SELECTEDVALUE(Scenario[Scenario Code], "{DEFAULT_SCENARIO}") '
     f'VAR pol = SELECTEDVALUE(Policy[Policy], "{DEFAULT_POLICY}") '
     'RETURN "Gösterilen: " & LOOKUPVALUE(Scenario[Scenario Tr], Scenario[Scenario Code], sc) & ", " '
     '& LOOKUPVALUE(Policy[Policy Label Tr], Policy[Policy], pol) & ". " '
     '& FORMAT(CALCULATE([Replications], Scenario[Scenario Code] = sc, Policy[Policy] = pol), "0") '
     '& " simüle tekrarın ortalaması, her biri bir yıl."', None, "Selected"),
]

# ---------------------------------------------------------------- Türkçe rapor (C4)
# Görselde gösterilen ölçü adı (model adı İngilizce kalır; Power BI "bu görsel için yeniden adlandır")
TR_MEASURES = {
    "Selected MC Rate": "Göreve hazır oranı", "Selected Shortfall Days": "İhtiyaç altı gün",
    "Selected Removals": "Motor sökümü", "Selected Unscheduled Removals": "Plansız söküm",
    "Selected Unscheduled Share": "Plansız payı", "Selected Kit Wait Days": "Kit bekleme (gün)",
    "Selected Aircraft Down Days": "Yerde uçak-gün", "Selected Total Cost": "Toplam maliyet",
    "Weekly MC Rate": "Göreve hazır oranı", "Required MC Rate": "İhtiyaç",
    "Critical Engines": "Kritik", "Warning Engines": "Uyarı", "Normal Engines": "Normal",
    "NMCM Aircraft": "NMCM (bakım)", "NMCS Aircraft": "NMCS (tedarik)",
    "Scheduled Removals (mean)": "Planlı söküm", "Unscheduled Removals (mean)": "Plansız söküm",
    "Kit Wait per Kit": "Kit bekleme (gün)", "MC Rate Optimized": "Önerilen", "MC Rate Rule-based": "Kural tabanlı",
    "Cost Change vs Rule-based": "Maliyet farkı", "Avg MC Rate": "Göreve hazır oranı",
    "Avg Shortfall Days": "İhtiyaç altı gün", "Avg Unscheduled Removals": "Plansız söküm",
    "Avg Kit Wait Days": "Kit bekleme (gün)", "Avg Total Cost": "Toplam maliyet", "Replications": "Tekrar",
    "Selection Note": "Seçim notu",
}
TR_MEASURE_SWAP = {"Selection Note": "Selection Note TR"}   # metin üreten ölçünün Türkçe eşi
# (tablo, model sütunu) → (Türkçe etiket sütunu veya None, görselde gösterilen ad)
TR_COLUMNS = {
    ("Scenario", "Scenario"): ("scenario_tr", "Senaryo"),
    ("Scenario", "Scenario Source"): ("scenario_source_tr", "Kaynak"),
    ("Policy", "Policy Label"): ("policy_label_tr", "Politika"),
    ("Base", "Base Name"): ("base_name_tr", "Üs"),
    ("Week", "Week"): (None, "Hafta"),
}
SIM_EN = ("Simulated fleet (NASA N-CMAPSS engines). Mission Capable (MC) rate counts engine-related causes only. "
          "Costs in relative units.")
TR_TEXT = {
    SIM_EN: "Simüle filo (NASA N-CMAPSS motorları). Göreve hazır (MC) oranı yalnızca motor kaynaklı nedenleri sayar. "
            "Maliyetler göreli birimdir.",
    "Fleet MC Rate": "Filo Göreve Hazır Oranı",
    "Are we mission capable, and where is the risk? Cards: per year, mean of replications; "
    "days below demand are base-days.":
        "Göreve hazır mıyız, risk nerede? Kartlar: yıllık, tekrarların ortalaması; ihtiyaç altı günler üs-gündür.",
    "MC rate (engine)": "Göreve hazır (motor)", "Days below demand": "İhtiyaç altı gün",
    "Unscheduled removals": "Plansız söküm", "Aircraft-days down": "Yerde uçak-gün", "Total cost": "Toplam maliyet",
    "MC rate by week and base (demand 80 %)": "Haftalık göreve hazır oranı, üslere göre (ihtiyaç %80)",
    "MC rate against demand by base": "Üslere göre göreve hazır oranı ve ihtiyaç",
    "Risk distribution: installed engines by risk class (weekly mean)":
        "Risk dağılımı: takılı motorlar, risk sınıfına göre (haftalık ortalama)",
    "How to read": "Nasıl okunur",
    "Critical: conservative remaining life under 7 days. Warning: 7 to 30 days. "
    "Risk uses the lower bound of the 80 % prediction interval. Pick a scenario and a policy at the top right; "
    "with nothing picked the page shows normal conditions under the recommended policy.":
        "Kritik: temkinli kalan ömür 7 günden az. Uyarı: 7 ile 30 gün arası. Risk, %80 tahmin aralığının alt sınırını "
        "kullanır. Sağ üstten bir senaryo ve politika seçin; seçim yoksa sayfa önerilen politikayla normal koşulları gösterir.",
    "Maintenance Load": "Bakım Yükü",
    "How much work, and what slows it down? Cards: per year, mean of replications; kit wait is per overhaul.":
        "Ne kadar iş var, ne yavaşlatıyor? Kartlar: yıllık, tekrarların ortalaması; kit bekleme revizyon başınadır.",
    "Engine removals": "Motor sökümü", "Share unscheduled": "Plansız payı", "Kit wait (days)": "Kit bekleme (gün)",
    "Engine removals per week (mean of replications)": "Haftalık motor sökümü (tekrarların ortalaması)",
    "Removals per year by base": "Üslere göre yıllık söküm",
    "Aircraft not mission capable by cause: NMCM maintenance, NMCS supply (weekly mean)":
        "Göreve hazır olmayan uçak, nedene göre: NMCM bakım, NMCS tedarik (haftalık ortalama)",
    "Kit wait per overhaul started that week (days)": "O hafta başlayan revizyon başına kit bekleme (gün)",
    "Scenario Comparison": "Senaryo Karşılaştırması",
    "What if conditions change, and does the recommended policy help? Means of the replications; "
    "details in the project report.":
        "Koşullar değişirse ne olur, önerilen politika işe yarıyor mu? Tekrarların ortalaması; ayrıntılar proje raporunda.",
    "MC rate by scenario: recommended against rule-based": "Senaryolara göre göreve hazır oranı: önerilen ve kural tabanlı",
    "Cost of the recommended policy against rule-based (negative = cheaper)":
        "Önerilen politikanın maliyeti, kural tabanlıya göre (negatif = daha ucuz)",
    "All scenarios and policies (includes scenarios saved from the Scenario lab)":
        "Bütün senaryolar ve politikalar (Senaryo laboratuvarında kaydedilenler dahil)",
}


# ---------------------------------------------------------------- yardımcılar
def nice(col: str) -> str:
    """snake_case → 'Title Case' (model sütun adı)."""
    return " ".join(w.upper() if w in ("id",) else w.capitalize() for w in col.split("_"))


def q(name: str) -> str:
    return name if name.replace("_", "").isalnum() else "'" + name.replace("'", "''") + "'"


def tag(*parts: str) -> str:
    return str(uuid.uuid5(NS, "|".join(parts)))


def hexid(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:20]


def tmdl_type(sql_type: str) -> str:
    if sql_type in ("int", "smallint", "tinyint", "bigint"):
        return "int64"
    if sql_type == "bit":
        return "boolean"
    if sql_type in ("date", "datetime", "datetime2"):
        return "dateTime"
    if sql_type in ("float", "real", "decimal", "numeric"):
        return "double"
    return "string"


def view_columns() -> dict[str, list[tuple[str, str]]]:
    with get_engine().connect() as c:
        rows = c.exec_driver_sql("""
            SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME LIKE 'vw[_]pbi[_]%' ORDER BY TABLE_NAME, ORDINAL_POSITION""").all()
    out: dict[str, list] = {}
    for t, c, dt in rows:
        out.setdefault(t, []).append((c, dt))
    return out


# ---------------------------------------------------------------- semantik model (TMDL)
def write_model(cols: dict) -> None:
    tables_dir = SM / "tables"
    if tables_dir.exists():
        shutil.rmtree(tables_dir)
    tables_dir.mkdir(parents=True)
    for name, view, hidden, sort_by in TABLES:
        if view not in cols:
            raise SystemExit(f"View not found: dbo.{view}")
        L = [f"table {q(name)}", f"\tlineageTag: {tag('t', name)}", ""]
        for c, dt in cols[view]:
            typ = tmdl_type(dt)
            L += [f"\tcolumn {q(nice(c))}", f"\t\tdataType: {typ}"]
            if typ == "dateTime":
                L.append("\t\tformatString: yyyy-mm-dd hh:nn")
            elif typ == "double" and any(k in c for k in ("readiness", "rate", "fraction", "quantile")):
                L.append(f"\t\tformatString: {FMT_PCT}")
            elif typ == "double":
                L.append(f"\t\tformatString: {FMT_DEC}")
            elif typ == "int64" and not c.endswith(("_id", "week", "seed", "sort_order")):
                L.append(f"\t\tformatString: {FMT_INT}")
            if hidden == "*" or c in hidden:
                L.append("\t\tisHidden")
            if c in sort_by:
                L.append(f"\t\tsortByColumn: {q(nice(sort_by[c]))}")
            L += [f"\t\tlineageTag: {tag('c', name, c)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {c}", "",
                  "\t\tannotation SummarizationSetBy = Automatic", ""]
        L += [f"\tpartition {q(name)} = m", "\t\tmode: import", "\t\tsource =", "\t\t\t\tlet",
              "\t\t\t\t    Source = Sql.Database(SqlServer, SqlDatabase),",
              f"\t\t\t\t    Data = Source{{[Schema=\"dbo\",Item=\"{view}\"]}}[Data]",
              "\t\t\t\tin", "\t\t\t\t    Data", "", "\tannotation PBI_ResultType = Table", ""]
        (tables_dir / f"{name}.tmdl").write_text("\n".join(L), encoding="utf-8")

    L = ["table _Measures", f"\tlineageTag: {tag('t', '_Measures')}", ""]
    for name, dax, fmt, folder in MEASURES:
        L += [f"\tmeasure {q(name)} = {dax}"]
        if fmt:
            L.append(f"\t\tformatString: {fmt}")
        L += [f"\t\tdisplayFolder: {folder}", f"\t\tlineageTag: {tag('m', name)}", ""]
    L += ["\tcolumn Value", "\t\tdataType: int64", "\t\tisHidden", "\t\tisNameInferred",
          f"\t\tlineageTag: {tag('c', '_Measures', 'Value')}", "\t\tsummarizeBy: none", "\t\tsourceColumn: [Value]", "",
          "\tpartition _Measures = calculated", "\t\tmode: import", "\t\tsource = ROW(\"Value\", 0)", ""]
    (tables_dir / "_Measures.tmdl").write_text("\n".join(L), encoding="utf-8")

    # Bağlantı parametreleri tek yerde (.env'deki sunucu ve veritabanı; Windows girişi)
    server = _env("NABIZ_DB_SERVER", "localhost")
    (SM / "expressions.tmdl").write_text("\n".join([
        f'expression SqlServer = "{server}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]',
        f"\tlineageTag: {tag('e', 'SqlServer')}", "", "\tannotation PBI_ResultType = Text", "",
        f'expression SqlDatabase = "{database_name()}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]',
        f"\tlineageTag: {tag('e', 'SqlDatabase')}", "", "\tannotation PBI_ResultType = Text", ""]), encoding="utf-8")

    rel = []
    for ft, fc, tt, tc in RELATIONSHIPS:
        rel += [f"relationship {tag('r', ft, fc, tt, tc)}", f"\tfromColumn: {q(ft)}.{q(nice(fc))}",
                f"\ttoColumn: {q(tt)}.{q(nice(tc))}", ""]
    (SM / "relationships.tmdl").write_text("\n".join(rel), encoding="utf-8")

    model = (SM / "model.tmdl").read_text(encoding="utf-8")
    model = "\n".join(l for l in model.splitlines() if not l.startswith("ref table ")).rstrip() + "\n\n"
    model += "\n".join(f"ref table {q(n)}" for n, *_ in TABLES) + "\nref table _Measures\n"
    (SM / "model.tmdl").write_text(model, encoding="utf-8")


def _env(key: str, default: str) -> str:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip()
    return default


# ---------------------------------------------------------------- tema
def write_theme(rpt: Path = RPT) -> str:
    t = THEME
    solid = lambda c: {"solid": {"color": c}}  # noqa: E731
    theme = {
        "name": t["name"], "dataColors": t["categorical"],
        "foreground": t["ink"]["primary"], "foregroundNeutralSecondary": t["ink"]["secondary"],
        "foregroundNeutralTertiary": t["ink"]["muted"],
        "background": t["surface"]["card"], "backgroundLight": t["surface"]["page"],
        "backgroundNeutral": t["surface"]["border"], "tableAccent": t["categorical"][0],
        "good": t["risk"]["normal"], "neutral": t["risk"]["warning"], "bad": t["risk"]["critical"],
        "textClasses": {
            "callout": {"fontSize": 24, "fontFace": t["font"]["title"], "color": t["ink"]["primary"]},
            "title": {"fontSize": 11, "fontFace": t["font"]["title"], "color": t["ink"]["primary"]},
            "header": {"fontSize": 11, "fontFace": t["font"]["title"], "color": t["ink"]["primary"]},
            "label": {"fontSize": 10, "fontFace": t["font"]["family"], "color": t["ink"]["secondary"]},
        },
        "visualStyles": {
            "page": {"*": {"background": [{"color": solid(t["surface"]["page"]), "transparency": 0}],
                           "outspace": [{"color": solid(t["surface"]["page"]), "transparency": 0}]}},
            "*": {"*": {
                "background": [{"show": True, "color": solid(t["surface"]["card"]), "transparency": 0}],
                "border": [{"show": True, "color": solid(t["surface"]["border"]), "radius": 6}],
                "dropShadow": [{"show": False}],
                "title": [{"fontColor": solid(t["ink"]["primary"]), "fontSize": 11}],
                "valueAxis": [{"gridlineColor": solid(t["surface"]["grid"]), "labelColor": solid(t["ink"]["secondary"])}],
                "categoryAxis": [{"labelColor": solid(t["ink"]["secondary"])}],
            }},
        },
    }
    fname = "NabizLight.json"
    reg = rpt / "StaticResources" / "RegisteredResources"
    reg.mkdir(parents=True, exist_ok=True)
    (reg / fname).write_text(json.dumps(theme, indent=2, ensure_ascii=False), encoding="utf-8")
    rj = rpt / "definition" / "report.json"
    report = json.loads(rj.read_text(encoding="utf-8"))
    base = report["themeCollection"]["baseTheme"]
    report["themeCollection"]["customTheme"] = {"name": fname, "reportVersionAtImport": base["reportVersionAtImport"],
                                                "type": "RegisteredResources"}
    report["resourcePackages"] = [p for p in report["resourcePackages"] if p["name"] != "RegisteredResources"]
    report["resourcePackages"].append({"name": "RegisteredResources", "type": "RegisteredResources",
                                       "items": [{"name": fname, "path": fname, "type": "CustomTheme"}]})
    rj.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return fname


# ---------------------------------------------------------------- rapor (PBIR)
def lit(v) -> dict:
    if isinstance(v, bool):
        return {"expr": {"Literal": {"Value": "true" if v else "false"}}}
    if isinstance(v, (int, float)):
        return {"expr": {"Literal": {"Value": f"{v}D"}}}
    return {"expr": {"Literal": {"Value": f"'{v}'"}}}


def col(table: str, column: str) -> dict:
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": nice(column)}}


def meas(name: str) -> dict:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": name}}


def proj(field: dict, display: str | None = None) -> dict:
    kind = "Column" if "Column" in field else "Measure"
    ent, prop = field[kind]["Expression"]["SourceRef"]["Entity"], field[kind]["Property"]
    out = {"field": field, "queryRef": f"{ent}.{prop}", "nativeQueryRef": prop}
    if display:
        out["displayName"] = display
    return out


def localize(field: dict, lang: str) -> tuple[dict, str | None]:
    """TR raporda: etiket sütunu *_tr olur, metin ölçüsü Türkçe eşine geçer, görselde Türkçe ad gösterilir."""
    if lang == "en":
        return field, None
    if "Measure" in field:
        name = field["Measure"]["Property"]
        return meas(TR_MEASURE_SWAP.get(name, name)), TR_MEASURES[name]
    ent, prop = field["Column"]["Expression"]["SourceRef"]["Entity"], field["Column"]["Property"]
    tr_col, label = TR_COLUMNS[(ent, prop)]
    return (col(ent, tr_col) if tr_col else field), label


def color(c: str) -> dict:
    return {"solid": {"color": lit(c)}}


class Page:
    CONTENT_Y = 84

    def __init__(self, title: str, subtitle: str, lang: str = "en", selection: bool = True):
        self.title, self.id, self.visuals, self.z, self.lang = title, hexid("page", title), [], 0, lang
        self.text(title, subtitle)
        if selection:   # senaryo ve politika: tek seçim; seçim yoksa ölçüler varsayılanı kullanır
            self.visual("slicer", (820, 6, 220, 66), {"Values": [col("Scenario", "scenario")]},
                        objects={"data": [{"properties": {"mode": lit("Dropdown")}}],
                                 "selection": [{"properties": {"singleSelect": lit(True)}}]})
            self.visual("slicer", (1050, 6, 210, 66), {"Values": [col("Policy", "policy_label")]},
                        objects={"data": [{"properties": {"mode": lit("Dropdown")}}],
                                 "selection": [{"properties": {"singleSelect": lit(True)}}]})

    def visual(self, vtype, pos, roles, title=None, objects=None, sort=None, labels=False):
        x, y, w, h = pos
        self.z += 1000
        v = {"visualType": vtype,
             "query": {"queryState": {r: {"projections": [proj(*localize(f, self.lang)) for f in fs]}
                                      for r, fs in roles.items()}},
             "objects": dict(objects or {}), "visualContainerObjects": {}}
        if sort:
            field, direction = sort
            v["query"]["sortDefinition"] = {"sort": [{"field": localize(field, self.lang)[0], "direction": direction}]}
        if labels:
            v["objects"]["labels"] = [{"properties": {"show": lit(True)}}]
        if title:
            v["visualContainerObjects"]["title"] = [{"properties": {"show": lit(True), "text": lit(title)}}]
            v["visualContainerObjects"]["subTitle"] = [{"properties": {"show": lit(False)}}]
        v = {k: val for k, val in v.items() if val != {}}
        self.visuals.append({"$schema": VISUAL_SCHEMA, "name": hexid(self.title, vtype, str(pos)),
                             "position": {"x": x, "y": y, "z": self.z, "width": w, "height": h, "tabOrder": self.z},
                             "visual": v})

    def text(self, title: str, subtitle: str, pos=(12, 4, 800, 70)):
        self.z += 1000
        runs = [{"textRuns": [{"value": title, "textStyle": {"fontFamily": THEME["font"]["title"], "fontSize": "18pt",
                                                             "color": THEME["ink"]["primary"]}}]}]
        if subtitle:
            runs.append({"textRuns": [{"value": subtitle, "textStyle": {"fontSize": "9pt",
                                                                        "color": THEME["ink"]["secondary"]}}]})
        x, y, w, h = pos
        self.visuals.append({"$schema": VISUAL_SCHEMA, "name": hexid(self.title, "text", title),
                             "position": {"x": x, "y": y, "z": self.z, "width": w, "height": h, "tabOrder": self.z},
                             "visual": {"visualType": "textbox",
                                        "objects": {"general": [{"properties": {"paragraphs": runs}}]},
                                        "visualContainerObjects": {"background": [{"properties": {"show": lit(False)}}],
                                                                   "border": [{"properties": {"show": lit(False)}}]}}})

    def cards(self, items, y=CONTENT_Y, h=100):
        w = (PAGE_W - 40 - 16 * (len(items) - 1)) // len(items)
        for i, (m, ttl) in enumerate(items):
            self.visual("card", (20 + i * (w + 16), y, w, h), {"Values": [meas(m)]}, title=ttl,
                        objects={"categoryLabels": [{"properties": {"show": lit(False)}}],
                                 "labels": [{"properties": {"labelDisplayUnits": lit(1)}}]})

    def note(self, pos, measure):
        """Seçim notu: hangi senaryo ve politikanın gösterildiğini yazar (yanlış okumaya karşı)."""
        self.visual("card", pos, {"Values": [meas(measure)]},
                    objects={"categoryLabels": [{"properties": {"show": lit(False)}}],
                             "labels": [{"properties": {"fontSize": lit(10), "color": color(THEME["ink"]["secondary"])}}]})


def measure_colors(pairs) -> list:
    return [{"properties": {"fill": color(c)}, "selector": {"metadata": f"_Measures.{m}"}} for m, c in pairs]


def build_pages(lang: str = "en") -> list[Page]:
    L = (lambda t: t) if lang == "en" else TR_TEXT.__getitem__   # çevirisi eksik metin KeyError verir
    sim = L(SIM_EN)
    Y = Page.CONTENT_Y
    risk = THEME["risk"]

    p1 = Page(L("Fleet MC Rate"), L("Are we mission capable, and where is the risk? Cards: per year, mean of replications; "
                                    "days below demand are base-days.") + " " + sim, lang)
    p1.cards([("Selected MC Rate", L("MC rate (engine)")),
              ("Selected Shortfall Days", L("Days below demand")),
              ("Selected Unscheduled Removals", L("Unscheduled removals")),
              ("Selected Aircraft Down Days", L("Aircraft-days down")),
              ("Selected Total Cost", L("Total cost"))])
    p1.visual("lineChart", (20, Y + 108, 820, 260),
              {"Category": [col("Week", "week")], "Y": [meas("Weekly MC Rate")], "Series": [col("Base", "base_name")]},
              title=L("MC rate by week and base (demand 80 %)"),
              objects={"lineStyles": [{"properties": {"lineChartType": lit("linear"), "strokeWidth": lit(2),
                                                      "showMarker": lit(False)}}],
                       "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]},
              sort=(col("Week", "week"), "Ascending"))
    p1.visual("clusteredColumnChart", (860, Y + 108, 400, 260),
              {"Category": [col("Base", "base_name")], "Y": [meas("Weekly MC Rate"), meas("Required MC Rate")]},
              title=L("MC rate against demand by base"),
              # etiketler çubuğun içinde, üst uçta: eksen %100'de bittiği için dışarıda üst üste biniyordu
              objects={"valueAxis": [{"properties": {"start": lit(0), "end": lit(1)}}],
                       "labels": [{"properties": {"show": lit(True), "labelPosition": lit("InsideEnd"),
                                                  "fontSize": lit(9), "color": color("#FFFFFF")}},
                                  {"properties": {"color": color(THEME["ink"]["primary"])},
                                   "selector": {"metadata": "_Measures.Required MC Rate"}}],
                       "dataPoint": measure_colors([("Weekly MC Rate", THEME["categorical"][0]),
                                                    ("Required MC Rate", THEME["context"])]),
                       "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]})
    p1.visual("columnChart", (20, Y + 384, 820, 238),
              {"Category": [col("Week", "week")],
               "Y": [meas("Critical Engines"), meas("Warning Engines"), meas("Normal Engines")]},
              title=L("Risk distribution: installed engines by risk class (weekly mean)"),
              sort=(col("Week", "week"), "Ascending"),
              objects={"dataPoint": measure_colors([("Critical Engines", risk["critical"]),
                                                    ("Warning Engines", risk["warning"]),
                                                    ("Normal Engines", risk["normal"])]),
                       "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]})
    p1.note((860, Y + 384, 400, 110), "Selection Note")
    p1.text(L("How to read"), L("Critical: conservative remaining life under 7 days. Warning: 7 to 30 days. "
            "Risk uses the lower bound of the 80 % prediction interval. Pick a scenario and a policy at the top right; "
            "with nothing picked the page shows normal conditions under the recommended policy."),
            pos=(860, Y + 504, 400, 118))

    p2 = Page(L("Maintenance Load"), L("How much work, and what slows it down? Cards: per year, mean of replications; "
                                       "kit wait is per overhaul.") + " " + sim, lang)
    p2.cards([("Selected Removals", L("Engine removals")),
              ("Selected Unscheduled Share", L("Share unscheduled")),
              ("Selected Kit Wait Days", L("Kit wait (days)")),
              ("Selected Aircraft Down Days", L("Aircraft-days down"))])
    p2.visual("columnChart", (20, Y + 108, 820, 260),
              {"Category": [col("Week", "week")],
               "Y": [meas("Scheduled Removals (mean)"), meas("Unscheduled Removals (mean)")]},
              title=L("Engine removals per week (mean of replications)"), sort=(col("Week", "week"), "Ascending"),
              objects={"dataPoint": measure_colors([("Scheduled Removals (mean)", THEME["categorical"][0]),
                                                    ("Unscheduled Removals (mean)", risk["critical"])]),
                       "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]})
    p2.visual("clusteredBarChart", (860, Y + 108, 400, 260),
              {"Category": [col("Base", "base_name")],
               "Y": [meas("Scheduled Removals (mean)"), meas("Unscheduled Removals (mean)")]},
              title=L("Removals per year by base"), labels=True,
              objects={"dataPoint": measure_colors([("Scheduled Removals (mean)", THEME["categorical"][0]),
                                                    ("Unscheduled Removals (mean)", risk["critical"])]),
                       "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]})
    p2.visual("columnChart", (20, Y + 384, 610, 238),
              {"Category": [col("Week", "week")], "Y": [meas("NMCM Aircraft"), meas("NMCS Aircraft")]},
              title=L("Aircraft not mission capable by cause: NMCM maintenance, NMCS supply (weekly mean)"),
              sort=(col("Week", "week"), "Ascending"),
              objects={"dataPoint": measure_colors([("NMCM Aircraft", THEME["categorical"][0]),
                                                    ("NMCS Aircraft", risk["warning"])]),
                       "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}],
                       "valueAxis": [{"properties": {"start": lit(0)}}]})
    p2.visual("lineChart", (650, Y + 384, 610, 238),
              {"Category": [col("Week", "week")], "Y": [meas("Kit Wait per Kit")]},
              title=L("Kit wait per overhaul started that week (days)"), sort=(col("Week", "week"), "Ascending"),
              objects={"lineStyles": [{"properties": {"lineChartType": lit("linear"), "showMarker": lit(False)}}],
                       "dataPoint": measure_colors([("Kit Wait per Kit", THEME["categorical"][1])]),
                       "valueAxis": [{"properties": {"start": lit(0)}}]})

    p3 = Page(L("Scenario Comparison"),
              L("What if conditions change, and does the recommended policy help? Means of the replications; "
                "details in the project report.") + " " + sim, lang, selection=False)
    p3.visual("clusteredBarChart", (20, Y, 610, 330),
              {"Category": [col("Scenario", "scenario")], "Y": [meas("MC Rate Optimized"), meas("MC Rate Rule-based")]},
              title=L("MC rate by scenario: recommended against rule-based"), labels=True,
              sort=(col("Scenario", "scenario"), "Ascending"),
              objects={"dataPoint": measure_colors([("MC Rate Optimized", THEME["categorical"][0]),
                                                    ("MC Rate Rule-based", THEME["context"])]),
                       "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]})
    p3.visual("clusteredBarChart", (650, Y, 610, 330),
              {"Category": [col("Scenario", "scenario")], "Y": [meas("Cost Change vs Rule-based")]},
              title=L("Cost of the recommended policy against rule-based (negative = cheaper)"), labels=True,
              sort=(col("Scenario", "scenario"), "Ascending"),
              objects={"dataPoint": measure_colors([("Cost Change vs Rule-based", THEME["categorical"][1])])})
    p3.visual("tableEx", (20, Y + 346, 1240, 276),
              {"Values": [col("Scenario", "scenario"), col("Scenario", "scenario_source"), col("Policy", "policy_label"),
                          meas("Avg MC Rate"), meas("Avg Shortfall Days"), meas("Avg Unscheduled Removals"),
                          meas("Avg Kit Wait Days"), meas("Avg Total Cost"), meas("Replications")]},
              title=L("All scenarios and policies (includes scenarios saved from the Scenario lab)"),
              sort=(col("Scenario", "scenario"), "Ascending"),
              # toplam satırı yok: farklı senaryoların ortalaması anlamsız ve yanıltıcı; başlıklar kaydırılır (sığsın)
              objects={"total": [{"properties": {"totals": lit(False)}}],
                       "columnHeaders": [{"properties": {"wordWrap": lit(True), "fontSize": lit(9)}}],
                       "values": [{"properties": {"fontSize": lit(9)}}]})
    return [p1, p2, p3]


def ensure_report(rpt: Path) -> None:
    """TR rapor iskeleti EN raporun kopyasıdır (aynı şema sürümleri, aynı modele göreli yol)."""
    if (rpt / "definition" / "report.json").exists():
        return
    shutil.copytree(RPT, rpt, ignore=shutil.ignore_patterns(".pbi", "localSettings.json", "cache.abf"))
    plat = json.loads((rpt / ".platform").read_text(encoding="utf-8"))     # kendi kimliği ve adı (EN ile çakışmasın)
    plat["metadata"]["displayName"] = rpt.name.removesuffix(".Report")
    plat["config"]["logicalId"] = tag("report", rpt.name)
    (rpt / ".platform").write_text(json.dumps(plat, indent=2), encoding="utf-8")
    pbip = json.loads((PBI / "Nabiz.pbip").read_text(encoding="utf-8"))
    pbip["artifacts"] = [{"report": {"path": rpt.name}}]
    (PBI / (rpt.name.removesuffix(".Report") + ".pbip")).write_text(json.dumps(pbip, indent=2), encoding="utf-8")


def write_report(pages: list[Page], rpt: Path = RPT) -> None:
    pdir = rpt / "definition" / "pages"
    old = json.loads((pdir / "pages.json").read_text(encoding="utf-8"))
    for d in pdir.iterdir():
        if d.is_dir():
            shutil.rmtree(d)
    page_schema = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json"
    for p in pages:
        d = pdir / p.id
        (d / "visuals").mkdir(parents=True)
        page = {"$schema": page_schema, "name": p.id, "displayName": p.title,
                "displayOption": "FitToPage", "height": PAGE_H, "width": PAGE_W}
        (d / "page.json").write_text(json.dumps(page, indent=2, ensure_ascii=False), encoding="utf-8")
        for v in p.visuals:
            vd = d / "visuals" / v["name"]
            vd.mkdir()
            (vd / "visual.json").write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding="utf-8")
    (pdir / "pages.json").write_text(json.dumps({"$schema": old["$schema"], "pageOrder": [p.id for p in pages],
                                                 "activePageName": pages[0].id}, indent=2), encoding="utf-8")


def main() -> None:
    if not (SM / "model.tmdl").exists() or not (RPT / "definition" / "report.json").exists():
        raise SystemExit("Skeleton not found: powerbi/Nabiz.* is missing.")
    apply_schema(config.path("src/nabiz/db/schema_powerbi.sql"))
    write_model(view_columns())
    for lang, rpt in REPORTS.items():
        ensure_report(rpt)
        theme = write_theme(rpt)
        pages = build_pages(lang)
        write_report(pages, rpt)
        print(f"{rpt.name}: theme {theme}, {len(pages)} pages, {sum(len(p.visuals) for p in pages)} visuals")
    print(f"Model: {len(TABLES) + 1} tables, {len(RELATIONSHIPS)} relationships, {len(MEASURES)} measures")


if __name__ == "__main__":
    main()
