"""Power BI projesi tutarlılık testleri (Desktop olmadan yakalanabilen hatalar).

- Her DAX ölçüsündeki 'Tablo'[Sütun] ve [Ölçü] referansı modelde var mı?
- Rapordaki her görselin kullandığı alan modelde var mı?
- İlişkilerin sütunları ve JSON dosyaları geçerli mi?
- TR ve EN raporlar aynı görselleri ve ölçüleri içeriyor mu (Faz 7, C4)?
"""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SM = ROOT / "powerbi" / "Nabiz.SemanticModel" / "definition"
RPT = ROOT / "powerbi" / "Nabiz.Report" / "definition"
RPT_TR = ROOT / "powerbi" / "Nabiz.TR.Report" / "definition"
REPORTS = [RPT, RPT_TR]
pytestmark = pytest.mark.skipif(not (SM / "tables").exists(), reason="run scripts/build_powerbi.py first")


def _model():
    cols, measures = {}, {}
    for f in (SM / "tables").glob("*.tmdl"):
        text = f.read_text(encoding="utf-8")
        table = re.match(r"table (.+)", text).group(1).strip().strip("'")
        cols[table] = {m.strip().strip("'") for m in re.findall(r"^\tcolumn (.+)$", text, re.M)}
        for name, dax in re.findall(r"^\tmeasure (.+?) = (.+)$", text, re.M):
            measures[name.strip().strip("'")] = dax
    return cols, measures


def test_dax_references_exist():
    cols, measures = _model()
    bad = []
    for name, dax in measures.items():
        for table, column in re.findall(r"'?([A-Za-z_][A-Za-z _]*?)'?\[([^\]]+)\]", dax):
            table = table.strip()
            if table and table not in cols:
                bad.append(f"{name}: table {table}")
            elif table and column not in cols[table]:
                bad.append(f"{name}: {table}[{column}]")
        for ref in re.findall(r"(?<![\w'\]])\[([^\]]+)\]", dax):
            if ref not in measures:
                bad.append(f"{name}: measure [{ref}]")
    assert not bad, bad


def test_relationship_columns_exist():
    cols, _ = _model()
    text = (SM / "relationships.tmdl").read_text(encoding="utf-8")
    for side in re.findall(r"(?:from|to)Column: (.+)", text):
        t, c = re.match(r"'?(.+?)'?\.'?(.+?)'?$", side.strip()).groups()
        assert c in cols[t], side


@pytest.mark.parametrize("rpt", REPORTS, ids=["en", "tr"])
def test_report_fields_exist_and_json_valid(rpt):
    cols, measures = _model()
    visuals = list(rpt.rglob("visual.json"))
    assert len(visuals) >= 20
    for f in visuals:
        v = json.loads(f.read_text(encoding="utf-8"))
        for role in v["visual"].get("query", {}).get("queryState", {}).values():
            for p in role["projections"]:
                field = p["field"]
                if "Measure" in field:
                    assert field["Measure"]["Property"] in measures, (f, field)
                else:
                    c = field["Column"]
                    assert c["Property"] in cols[c["Expression"]["SourceRef"]["Entity"]], (f, field)
    pages = json.loads((rpt / "pages" / "pages.json").read_text(encoding="utf-8"))
    assert len(pages["pageOrder"]) == 3


@pytest.mark.parametrize("rpt", REPORTS, ids=["en", "tr"])
def test_tables_have_no_total_row_and_card_titles_short(rpt):
    for f in rpt.rglob("visual.json"):
        v = json.loads(f.read_text(encoding="utf-8"))["visual"]
        if v["visualType"] == "tableEx":
            assert v["objects"]["total"][0]["properties"]["totals"]["expr"]["Literal"]["Value"] == "false"
        if v["visualType"] == "card" and "title" in v.get("visualContainerObjects", {}):
            title = v["visualContainerObjects"]["title"][0]["properties"]["text"]["expr"]["Literal"]["Value"]
            assert len(title.strip("'")) <= 22, title     # tek satıra sığmalı (kart ~230 px)


# --- İki dilli rapor (C4) -------------------------------------------------
# TR raporda etiket sütunu Türkçe eşine, metin ölçüsü Türkçe eşine geçer; karşılaştırmada EN adına geri çevrilir
TR_BACK = {"Scenario Tr": "Scenario", "Scenario Source Tr": "Scenario Source", "Policy Label Tr": "Policy Label",
           "Base Name Tr": "Base Name", "Selection Note TR": "Selection Note"}


def _structure(rpt):
    """Sayfa sırasıyla her görselin türü, konumu, rolleri ve alanları (metinler hariç)."""
    order = json.loads((rpt / "pages" / "pages.json").read_text(encoding="utf-8"))["pageOrder"]
    out = []
    for pid in order:
        vis = []
        for f in (rpt / "pages" / pid / "visuals").rglob("visual.json"):
            v = json.loads(f.read_text(encoding="utf-8"))
            q = v["visual"].get("query", {}).get("queryState", {})
            roles = {r: [TR_BACK.get(p["nativeQueryRef"], p["nativeQueryRef"]) for p in role["projections"]]
                     for r, role in q.items()}
            pos = v["position"]
            vis.append((pos["x"], pos["y"], pos["width"], pos["height"], v["visual"]["visualType"], json.dumps(roles)))
        out.append(sorted(vis))
    return out


def _texts(rpt):
    out = []
    for f in rpt.rglob("visual.json"):
        v = json.loads(f.read_text(encoding="utf-8"))["visual"]
        for t in v.get("visualContainerObjects", {}).get("title", []):
            out.append(t["properties"]["text"]["expr"]["Literal"]["Value"].strip("'"))
        for para in v.get("objects", {}).get("general", [{}])[0].get("properties", {}).get("paragraphs", []):
            out += [r["value"] for r in para["textRuns"]]
        for role in v.get("query", {}).get("queryState", {}).values():
            out += [p["displayName"] for p in role["projections"] if "displayName" in p]
    return out


@pytest.mark.skipif(not RPT_TR.exists(), reason="run scripts/build_powerbi.py first")
def test_tr_and_en_reports_have_the_same_visuals_and_measures():
    assert _structure(RPT) == _structure(RPT_TR)


@pytest.mark.skipif(not RPT_TR.exists(), reason="run scripts/build_powerbi.py first")
def test_tr_report_is_translated():
    en, tr = set(_texts(RPT)), _texts(RPT_TR)
    same = {t for t in tr if t in en} - {"Normal"}
    assert not same, same                                   # İngilizce metin kalmadı
    assert all(" ".join(tr).count(w) == 0 for w in ("hazırlık", "Hazırlık"))     # arayüzdeki terim kuralı
    for f in RPT_TR.rglob("visual.json"):                   # her alanın Türkçe görünen adı var
        v = json.loads(f.read_text(encoding="utf-8"))["visual"]
        for role in v.get("query", {}).get("queryState", {}).values():
            assert all("displayName" in p for p in role["projections"]), f
    pages = json.loads((RPT_TR / "pages" / "pages.json").read_text(encoding="utf-8"))["pageOrder"]
    names = [json.loads((RPT_TR / "pages" / p / "page.json").read_text(encoding="utf-8"))["displayName"] for p in pages]
    assert names == ["Filo Göreve Hazır Oranı", "Bakım Yükü", "Senaryo Karşılaştırması"]


def test_both_reports_use_the_same_model():
    for rpt in REPORTS:
        pbir = json.loads((rpt.parent / "definition.pbir").read_text(encoding="utf-8"))
        assert pbir["datasetReference"]["byPath"]["path"] == "../Nabiz.SemanticModel"
    ids = {json.loads((r.parent / ".platform").read_text(encoding="utf-8"))["config"]["logicalId"] for r in REPORTS}
    assert len(ids) == 2
