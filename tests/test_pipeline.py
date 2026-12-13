import httpx

from conftest import FakeLLM
from scout.evaluate import fraud_report
from scout.export import to_csv
from scout.models import Brief
from scout.pipeline import run
from scout.providers.demo import DemoProvider, generate
from scout.providers.tgstat import TGStatProvider
from scout.store import Store


def test_demo_run_meets_shortlist_size_and_explains(brief, tmp_path):
    sl = run(brief, DemoProvider(), Store(f"sqlite:///{tmp_path}/s.db"), use_llm=False)
    assert len(sl.channels) == 50
    assert sl.elapsed_seconds < 600
    assert all(c.explanation and c.fraud.risk != "high" for c in sl.channels)
    assert len(sl.flagged) == sl.excluded["high_risk"] and all(c.fraud.reasons for c in sl.flagged)
    assert [c.rank for c in sl.channels] == list(range(1, 51))
    assert sl.budget_plan_total <= brief.total_budget
    assert sum(c.price.price_per_post for c in sl.channels if c.in_budget_plan) == sl.budget_plan_total


def test_cache_is_used(brief, tmp_path):
    store = Store(f"sqlite:///{tmp_path}/s.db")
    p = DemoProvider()
    run(brief, p, store, use_llm=False)
    calls = []
    p.fetch = lambda u: calls.append(u)  # noqa: E731 - any fetch now would be a cache miss
    run(brief, p, store, use_llm=False)
    assert calls == []


def test_llm_fit_is_used_for_top_candidates(brief):
    llm = FakeLLM(fit=95)
    sl = run(brief, DemoProvider(), None, use_llm=True, llm_client=llm)
    assert llm.calls >= 1 and sl.llm_cost_usd > 0
    assert sl.channels[0].fit.method == "llm" and "budgeting" in sl.channels[0].explanation


def test_fraud_recall_above_80_percent_on_held_out_seeds():
    for seed in (101, 202, 303):
        r = fraud_report(*generate(300, seed))
        assert r["recall"] >= 0.8, r
        assert r["false_alarm_rate"] <= 0.1, r


def test_csv_export(brief):
    sl = run(brief, DemoProvider(), None, use_llm=False)
    lines = to_csv(sl).splitlines()
    assert lines[0].startswith("rank,username") and len(lines) == 51


def test_tgstat_provider_parses_responses():
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.params["token"] == "t"
        path = req.url.path
        if path == "/channels/search":
            return httpx.Response(200, json={"status": "ok", "response": {"items": [{"username": "@finchan"}]}})
        if path == "/channels/get":
            return httpx.Response(200, json={"status": "ok", "response": {"title": "Fin", "about": "money",
                                                                           "participants_count": 12000}})
        if path == "/channels/posts":
            return httpx.Response(200, json={"status": "ok", "response": {"items": [
                {"id": 1, "date": 1764547200, "text": "budget", "views": 2000, "forwards_count": 4}]}})
        if path == "/channels/subscribers":
            return httpx.Response(200, json={"status": "ok", "response": {"items": [
                {"period": "2026-11-30", "participants_count": 11900}]}})
        if path == "/channels/mentions":
            return httpx.Response(200, json={"status": "ok", "response": {"items": [
                {"mentionDate": 1764460800, "channel": {"username": "@other"}}]}})
        return httpx.Response(404)

    p = TGStatProvider(token="t", client=httpx.Client(base_url="https://api.tgstat.ru", transport=httpx.MockTransport(handler)))
    b = Brief(product="x", topic="finance", audience="y", total_budget=1, max_price_per_post=1, target_cpf=1)
    assert p.search(b) == ["finchan"]
    ch = p.fetch("finchan")
    assert ch.subscribers == 12000 and ch.posts[0].views == 2000 and ch.subscriber_history[0].subscribers == 11900
    assert len(ch.inbound_mentions) == 1 and p.similar("finchan") == ["other"]
