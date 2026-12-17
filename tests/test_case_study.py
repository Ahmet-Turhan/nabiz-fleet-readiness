"""Vaka çalışmasındaki sayılar README'deki doğrulanmış sonuçlarla aynı mı?"""
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("case_study", ROOT / "scripts" / "build_case_study.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)
README = (ROOT / "README.md").read_text(encoding="utf-8")


def test_every_result_number_appears_in_readme():
    for key, value in cs.RESULTS.items():
        for part in value.replace("→", " ").split():
            assert part in README, f"{key}: {part} not in README"


def test_both_languages_have_the_same_rows():
    en, tr = cs.TEXT["en"], cs.TEXT["tr"]
    assert set(en) == set(tr)
    assert len(en["res"]) == len(tr["res"]) and len(en["built"]) == len(tr["built"])
    # her satır aynı sayı yer tutucularını kullanır
    for (_, a), (_, b) in zip(en["res"], tr["res"]):
        assert sorted(re.findall(r"\{(\w+)\}", a)) == sorted(re.findall(r"\{(\w+)\}", b))


def test_turkish_uses_decimal_comma():
    html = cs.html(cs.TEXT["tr"])
    assert "8,2" in html and "%96,1" in html and "8.2" not in html
