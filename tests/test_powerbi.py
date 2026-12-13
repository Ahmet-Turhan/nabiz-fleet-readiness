"""Power BI projesi tutarlılık testleri (Desktop olmadan yakalanabilen hatalar).

- Her DAX ölçüsündeki 'Tablo'[Sütun] ve [Ölçü] referansı modelde var mı?
- Rapordaki her görselin kullandığı alan modelde var mı?
- İlişkilerin sütunları ve JSON dosyaları geçerli mi?
"""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SM = ROOT / "powerbi" / "Nabiz.SemanticModel" / "definition"
RPT = ROOT / "powerbi" / "Nabiz.Report" / "definition"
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


def test_report_fields_exist_and_json_valid():
    cols, measures = _model()
    visuals = list(RPT.rglob("visual.json"))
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
    pages = json.loads((RPT / "pages" / "pages.json").read_text(encoding="utf-8"))
    assert len(pages["pageOrder"]) == 3


def test_tables_have_no_total_row_and_card_titles_short():
    for f in RPT.rglob("visual.json"):
        v = json.loads(f.read_text(encoding="utf-8"))["visual"]
        if v["visualType"] == "tableEx":
            assert v["objects"]["total"][0]["properties"]["totals"]["expr"]["Literal"]["Value"] == "false"
        if v["visualType"] == "card" and "title" in v.get("visualContainerObjects", {}):
            title = v["visualContainerObjects"]["title"][0]["properties"]["text"]["expr"]["Literal"]["Value"]
            assert len(title.strip("'")) <= 22, title     # tek satıra sığmalı (kart ~230 px)
