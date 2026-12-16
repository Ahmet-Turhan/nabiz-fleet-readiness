"""NABIZ Asistan (Faz 8, D2): sayı doğrulama, sağlayıcı hataları, araç döngüsü ve salt-okur kuralı.
Gerçek model çağrılmaz (sahte model); CI'da anahtar gerekmez. Veritabanı isteyen testler veri yoksa atlanır."""
import json
import sys
import warnings
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
warnings.filterwarnings("ignore", category=DeprecationWarning)

from nabiz.assistant import llm, service, tools, verify  # noqa: E402
from nabiz.errors import NabizError  # noqa: E402

GROQ = llm.Settings("https://api.groq.com/openai/v1", "openai/gpt-oss-120b", "test-key")


# --- Sayı doğrulama ------------------------------------------------------------------------------------------------
def test_numbers_inside_ids_are_skipped():
    t = "ESN-40646 on TRN-02 (WO-3, d214, q05, HPT+LPT) has 2.6 days; ESN‑42681 too"
    assert [r for r, _ in verify.numbers_in(t)] == ["2.6"]


def test_formats_rounding_and_rates_are_accepted():
    src = [{"mc": 0.971, "days": 2.634, "esn": "ESN-40646", "ready": 33}]
    for text in ("%97,1", "97.1 %", "2.6 days", "2.63", "33 aircraft"):
        assert verify.check(text, src)["unverified"] == [], text


def test_invented_numbers_are_flagged():
    r = verify.check("MC rate is 95.0 % and 12 engines are Critical.", [{"mc": 0.971, "critical": 3}])
    assert r == {"checked": 2, "unverified": ["95.0", "12"]}


def test_differences_counts_and_allowed_numbers():
    src = [{"a": 95.4, "b": 93.6, "c": 15.2, "d": 1.7, "engines": ["x", "y", "z"]}]
    assert verify.check("95.4 % vs 93.6 %, 1.8 points better, 3 engines, day 212", src, allowed=[212.0])["unverified"] == []
    # fark sadece cevapta geçen sayılardan: kaynaklardaki 15.2 − 1.7 = 13.5 tek başına yazılırsa uydurmadır
    assert verify.check("1.8 points better; baseline 13.5", src)["unverified"] == ["1.8", "13.5"]
    # bugünün günü cevapta yazmasa da fark için kullanılır: planlı gün 223, bugün 212 -> "11 gün sonra"
    assert verify.check("removal on day 223 (in 11 days)", [{"planned_day": 223}], anchors=[212.0])["unverified"] == []
    assert verify.check("removal on day 223 (in 12 days)", [{"planned_day": 223}], anchors=[212.0])["unverified"] == ["12"]


# --- Sağlayıcı istemcisi -------------------------------------------------------------------------------------------
def test_settings_env_overrides_and_local_needs_no_key(monkeypatch):
    monkeypatch.setenv("NABIZ_LLM_BASE_URL", "http://localhost:11434/v1/")
    monkeypatch.setenv("NABIZ_LLM_MODEL", "qwen3:8b")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("NABIZ_LLM_API_KEY", "")
    monkeypatch.setattr(llm.config, "path", lambda p: Path("does-not-exist") / p)     # .env okunmasın
    s = llm.settings()
    assert (s.base_url, s.model, s.local, s.configured, s.provider) == (
        "http://localhost:11434/v1", "qwen3:8b", True, True, "local")
    assert not llm.Settings("https://api.groq.com/openai/v1", "m", "").configured


@pytest.mark.parametrize("status, headers, code", [
    (429, {"retry-after": "7"}, "assistant.rate_limited"),
    (401, {}, "assistant.auth"),
    (500, {}, "assistant.provider_error"),
])
def test_provider_errors_become_coded_errors(monkeypatch, status, headers, code):
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: httpx.Response(status, headers=headers, json={}))
    with pytest.raises(NabizError) as e:
        llm.chat([{"role": "user", "content": "x"}], None, GROQ)
    assert e.value.code == code
    if code == "assistant.rate_limited":
        assert e.value.params == {"seconds": 7} and e.value.status == 429


def test_broken_tool_call_is_retried_once(monkeypatch):
    replies = [httpx.Response(400, json={"error": {"code": "tool_use_failed"}}),
               httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})]
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: replies.pop(0))
    assert llm.chat([], None, GROQ) == {"content": "ok"}
    replies[:] = [httpx.Response(400, json={"error": {"code": "tool_use_failed"}})] * 2
    with pytest.raises(NabizError) as e:
        llm.chat([], None, GROQ)
    assert e.value.code == "assistant.provider_error" and len(replies) == 0


def test_short_rate_limit_waits_only_when_enabled(monkeypatch):
    replies = [httpx.Response(429, headers={"retry-after": "2"}, json={}),
               httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})]
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: replies.pop(0))
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    monkeypatch.setattr(llm, "RATE_LIMIT_WAIT_S", 90)
    assert llm.chat([], None, GROQ) == {"content": "ok"}
    monkeypatch.setattr(llm, "RATE_LIMIT_WAIT_S", None)                  # uygulama: config 0 -> hemen hata
    replies[:] = [httpx.Response(429, headers={"retry-after": "2"}, json={})]
    with pytest.raises(NabizError) as e:
        llm.chat([], None, GROQ)
    assert e.value.code == "assistant.rate_limited"


def test_unreachable_and_key_not_sent_to_local(monkeypatch):
    seen = {}

    def post(url, json, headers, timeout):
        seen.update(url=url, headers=headers)
        raise httpx.ConnectError("down")
    monkeypatch.setattr(llm.httpx, "post", post)
    with pytest.raises(NabizError) as e:
        llm.chat([], None, llm.Settings("http://localhost:11434/v1", "qwen3:8b", ""))
    assert e.value.code == "assistant.unreachable" and seen["headers"] == {}
    assert seen["url"] == "http://localhost:11434/v1/chat/completions"


# --- Asistan döngüsü (sahte model, sahte araçlar) ------------------------------------------------------------------
def _call(name, args, i=0):
    return {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


class FakeModel:
    """Sırayla verilen cevapları döndürür ve gelen mesajları kaydeder."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, messages, tool_schemas, s):
        self.calls.append({"messages": [dict(m) for m in messages], "tools": tool_schemas})
        return self.replies.pop(0)


@pytest.fixture
def fake(monkeypatch):
    ran = []

    def run(name, args, day):
        ran.append((name, args, day))
        return {"day": day, "fleet": {"mc_rate_pct": 97.1, "aircraft_ready": 33}}
    monkeypatch.setattr(service.tools, "run", run)

    def use(*replies):
        m = FakeModel(*replies)
        monkeypatch.setattr(service.llm, "chat", m)
        return m, ran
    return use


def test_tool_loop_sources_and_verified_numbers(fake):
    m, ran = fake({"content": "", "tool_calls": [_call("get_fleet_status", {"day": 5})]},
                  {"content": "Fleet MC rate is 97.1 % today (33 aircraft ready)."})
    r = service.ask("What is the MC rate?", "en", 212, settings=GROQ)
    assert ran == [("get_fleet_status", {"day": 5}, 212)]                    # gün istekten gelir
    assert r["sources"] == [{"tool": "get_fleet_status", "args": {}, "api": "GET /fleet/summary", "ok": True}]
    assert r["numbers"] == {"checked": 2, "unverified": []} and not r["refused"]
    assert "day 212" in m.calls[0]["messages"][0]["content"] and "English" in m.calls[0]["messages"][0]["content"]
    assert m.calls[1]["messages"][-1]["role"] == "tool"


def test_local_model_thinking_is_removed(fake):
    fake({"content": "<think>maybe 55 %?</think>\nNo tools needed."})
    r = service.ask("What does NMCS mean?", "en", 0, settings=GROQ)
    assert r["answer"] == "No tools needed." and r["numbers"]["checked"] == 0


def test_invented_number_is_reported_after_one_revision(fake):
    m, _ = fake({"content": "", "tool_calls": [_call("get_fleet_status", {})]}, {"content": "MC rate is 88.4 %."},
                {"content": "MC rate is 88.4 %."})
    r = service.ask("MC?", "en", 212, settings=GROQ)
    assert r["numbers"]["unverified"] == ["88.4"] and r["revised"]
    assert "88.4" in m.calls[2]["messages"][-1]["content"] and m.calls[2]["tools"]        # uyarı + araçlar açık


def test_revision_fixes_an_answer_without_tools(fake):
    _, ran = fake({"content": "ESN-20604 has 12.3 days left."},
                  {"content": "", "tool_calls": [_call("get_fleet_status", {})]},
                  {"content": "Fleet MC rate is 97.1 %."})
    r = service.ask("MC?", "en", 212, settings=GROQ)
    assert r["revised"] and r["numbers"]["unverified"] == [] and len(ran) == 1


def test_out_of_scope_is_refused_without_tools(fake):
    _, ran = fake({"content": "[[DECLINE]] Bu soru NABIZ filosunun kapsamı dışında."})
    r = service.ask("Yarın hava nasıl?", "tr", 212, settings=GROQ)
    assert r["refused"] and ran == [] and r["answer"].startswith("Bu soru")


def test_tool_calls_are_capped(fake):
    m, ran = fake(*[{"content": "", "tool_calls": [_call("get_alerts", {}, i)]} for i in range(4)],
                  {"content": "Done."})
    service.ask("x", "en", 1, settings=GROQ)
    assert len(ran) == 4 and m.calls[-1]["tools"] is None                    # 5. turda araç verilmez


def test_history_is_trimmed_and_question_validated(fake):
    m, _ = fake({"content": "Ok."})
    hist = [{"question": f"q{i}", "answer": f"a{i}"} for i in range(5)]
    service.ask("next", "en", 0, hist, settings=GROQ)
    users = [x["content"] for x in m.calls[0]["messages"] if x["role"] == "user"]
    assert users == ["q2", "q3", "q4", "next"]
    with pytest.raises(NabizError) as e:
        service.ask("  ", "en", 0, settings=GROQ)
    assert e.value.code == "assistant.question_length"
    with pytest.raises(NabizError) as e:
        service.ask("q", "en", 0, settings=llm.Settings("https://api.groq.com/openai/v1", "m", ""))
    assert e.value.code == "assistant.not_configured" and e.value.status == 503


# --- Salt-okur kuralı ve araç tanımları ----------------------------------------------------------------------------
def test_schemas_match_registry_and_no_writing_tools():
    names = [s["function"]["name"] for s in tools.SCHEMAS]
    assert sorted(names) == sorted(tools.REGISTRY) and len(names) == len(set(names))
    writes = [a for _, _, a in tools.REGISTRY.values() if not a.startswith("GET")]
    assert writes == ["POST /scenarios (save: false)", "POST /scenarios/shock"]
    assert not any(w in " ".join(names) for w in ("create", "update", "delete", "save", "assign", "cancel"))


def test_alert_texts_cover_every_alert_code():
    from nabiz.api.alerts import SEVERITY
    assert set(tools.ALERT_TEXT) == set(SEVERITY)


def test_what_if_never_saves(monkeypatch):
    from nabiz.api.routes import scenarios
    seen = {}

    def fake_run(req):
        seen["req"] = req
        stats = {k: {"mean": 0.5, "p5": 0.4, "p10": 0.45, "p95": 0.6} for k in
                 ("readiness_mean", "shortfall_days", "unscheduled_removals", "aircraft_down_days", "total_cost",
                  "kit_wait_mean")}
        return {"result": {"replications": 10, "policies": {"optimized": stats, "rule_based": stats}},
                "baseline": {"policies": {"optimized": stats}}}
    monkeypatch.setattr(scenarios, "run_scenario", fake_run)
    out = tools.run("run_what_if", {"tempo_factor": 1.3}, 0)
    assert seen["req"].save is False and seen["req"].overrides == {"tempo_factor": 1.3} and out["saved"] is False
    assert tools.run("run_what_if", {}, 0) == {"error": "invalid value for what_if"}


def test_unknown_tool_and_bad_arguments_return_errors():
    assert "error" in tools.run("delete_everything", {}, 0)
    assert "error" in tools.run("get_parts", {"bogus": 1}, 0)


# --- Uç noktalar ---------------------------------------------------------------------------------------------------
def test_endpoints_without_configuration(monkeypatch):
    from fastapi.testclient import TestClient

    from nabiz.api.main import app
    monkeypatch.setattr(llm, "settings", lambda: llm.Settings("https://api.groq.com/openai/v1", "m", ""))
    c = TestClient(app)
    assert c.get("/assistant/status").json() == {"configured": False, "provider": "groq", "model": None,
                                                 "data_leaves_computer": False}
    r = c.post("/assistant/ask", json={"question": "MC?", "lang": "tr", "day": 3})
    assert r.status_code == 503 and r.json()["code"] == "assistant.not_configured"
    assert "test-key" not in r.text and "GROQ_API_KEY" in r.json()["detail"]


# --- Gerçek araçlar (veritabanı ve Faz 1-3 çıktıları gerekir) ------------------------------------------------------
def _db_ready() -> bool:
    try:
        from nabiz.db.connection import get_engine
        with get_engine().connect() as c:
            return bool(c.exec_driver_sql("SELECT COUNT(*) FROM dbo.scenario_run").scalar())
    except Exception:
        return False


needs_db = pytest.mark.skipif(not _db_ready(), reason="database with Phase 2-3 data not available")


@needs_db
def test_real_tools_are_compact_and_consistent():
    fs = tools.run("get_fleet_status", {}, 212)
    assert fs["fleet"]["mc_rate_pct"] == 97.1 and {b["base"] for b in fs["bases"]} == {"TRN", "AIR", "PAT"}
    both = tools.run("list_engines", {"base": "PAT", "risk": "Critical,warning"}, 212)
    assert both["filter"]["risk"] == "Critical,Warning" and both["matching_engines"] == 3
    eng = tools.run("list_engines", {"base": "Training", "risk": "Critical"}, 212)
    assert eng["filter"]["base"] == "TRN" and all(e["risk"] == "Critical" for e in eng["engines"])
    e = eng["engines"][0]
    assert e["days_left_conservative"] <= e["days_left_median"] <= e["days_left_upper"]
    for name, args in (("get_alerts", {}), ("get_parts", {}), ("get_maintenance_plan", {}), ("compare_policies", {}),
                       ("get_scenario", {"name": "lead_time_x2"}), ("get_alert_accuracy", {}),
                       ("get_engine", {"esn": e["esn"]})):
        out = tools.run(name, args, 212)
        assert "error" not in out and len(json.dumps(out)) < 4000, name          # modele kısa özet


@needs_db
def test_scenario_endpoint_save_false_writes_nothing():
    from nabiz.api.routes import scenarios
    from nabiz.db.connection import get_engine

    def count():
        with get_engine().connect() as c:
            return c.exec_driver_sql("SELECT COUNT(*) FROM dbo.scenario").scalar()
    before = count()
    r = scenarios.run_scenario(scenarios.ScenarioRequest(overrides={"tempo_factor": 1.1}, save=False))
    assert r["scenario_id"] is None and r["saved"] is False and count() == before
