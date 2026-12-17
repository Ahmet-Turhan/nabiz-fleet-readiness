"""Gerçek veri şablonları: dosyalar var, başlıklar belgelenen alanlarla aynı, sensör adları N-CMAPSS ile uyumlu."""
import csv
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TPL = ROOT / "docs" / "templates"
SENSORS = ["T24", "T30", "T48", "T50", "P15", "P2", "P21", "P24", "Ps30", "P40", "P50", "Nf", "Nc", "Wf"]

EXPECTED = {
    "engines.csv": ["engine_serial", "engine_model", "aircraft_id", "base_id", "position", "installed_date",
                    "typical_flight_hours", "status"],
    "flight_sensor_samples.csv": ["engine_serial", "flight_cycle", "flight_date", "sample_time_s",
                                  "alt_ft", "mach", "tra_pct", "t2_degR", *SENSORS],
    "maintenance_events.csv": ["engine_serial", "event_date", "flight_cycle_at_event", "event_type",
                               "removal_reason", "modules_found_degraded", "kits_used", "work_order_ref"],
    "kit_stock.csv": ["kit_id", "on_hand", "on_order", "base_stock", "lead_time_days", "unit_cost"],
}


def _rows(name):
    with open(TPL / name, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


def test_templates_have_the_documented_columns():
    doc = (TPL / "README.md").read_text(encoding="utf-8")
    for name, cols in EXPECTED.items():
        rows = _rows(name)
        assert rows[0] == cols, name
        assert len(rows) >= 2 and all(len(r) == len(cols) for r in rows[1:]), name
        assert f"`{name}`" in doc
        for c in cols:
            assert f"`{c}`" in doc, f"{name}: {c} not documented"


def test_example_rows_are_marked_as_examples():
    for name in ("engines.csv", "flight_sensor_samples.csv", "maintenance_events.csv"):
        assert all(r[0].startswith("ESN-EXAMPLE-") for r in _rows(name)[1:]), name


def test_sensor_template_matches_the_model_inputs():
    # operasyon koşulları modelin W girdileriyle aynı sırada
    w_cols = tomllib.loads((ROOT / "config" / "ml.toml").read_text(encoding="utf-8"))
    w = next(v for v in _find(w_cols, "w_cols"))
    assert w == ["alt", "Mach", "TRA", "T2"]
    assert _rows("flight_sensor_samples.csv")[0][4:8] == ["alt_ft", "mach", "tra_pct", "t2_degR"]


def test_kit_ids_are_the_fleet_kits():
    kits = {r[0] for r in _rows("kit_stock.csv")[1:]}
    assert kits <= {"fan", "LPC", "HPC", "HPT", "LPT"}


def _find(d, key):
    # iç içe toml tablosunda anahtarı arar
    if isinstance(d, dict):
        for k, v in d.items():
            if k == key:
                yield v
            else:
                yield from _find(v, key)
