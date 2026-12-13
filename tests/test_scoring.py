from datetime import date, timedelta

from conftest import make_channel
from scout.config import Settings
from scout.fraud import assess, subscriber_spikes
from scout.metrics import is_ad, quality
from scout.models import SubscriberPoint
from scout.pricing import forecast
from scout.ranking import plan_budget, score
from scout.models import Fit

S = Settings()


def risk(ch):
    return assess(ch, quality(ch), S)


def test_clean_channel_is_low_risk():
    f = risk(make_channel())
    assert f.risk == "low" and f.reasons == []


def test_quality_metrics():
    q = quality(make_channel())
    assert 0.15 < q.er < 0.3
    assert q.posts_per_day == 2.0
    assert q.age_days > 600 and q.score > 0.7


def test_ad_detection():
    assert is_ad("#ad Partner post") and is_ad("Реклама. erid: 2Vtzq") and not is_ad("Adding a new budget tip")


def test_bought_subscribers_spike_without_mention():
    hist = [10000] * 60 + [16000] * 30
    ch = make_channel(subs=16000, history=hist, views=[900 + i * 37 % 300 for i in range(30)])
    f = risk(ch)
    assert f.risk == "high" and any("jumped" in r for r in f.reasons)


def test_spike_with_mention_is_not_flagged():
    hist = [10000] * 60 + [13000] * 30
    spike_day = date(2026, 12, 1) - timedelta(days=29)
    ch = make_channel(subs=13000, history=hist, mentions=[SubscriberPoint(day=spike_day, subscribers=0)])
    assert subscriber_spikes(ch, S) == []


def test_flat_views():
    f = risk(make_channel(views=[5000 + (i % 3) for i in range(30)]))
    assert f.risk == "high" and any("identical" in r for r in f.reasons)


def test_dead_audience():
    f = risk(make_channel(subs=200_000, views=[2000 + i * 53 % 900 for i in range(30)]))
    assert f.risk in ("medium", "high") and any("see a post" in r for r in f.reasons)


def test_farm_reposts():
    src = ["promo_farm_1" if i % 3 == 0 else None for i in range(30)]
    f = risk(make_channel(forwards_from=src))
    assert any("promotion farms" in r for r in f.reasons)


def test_price_forecast_sources():
    ch = make_channel(price=None)
    q = quality(ch)
    p = forecast(ch, q, risk(ch), S)
    assert p.price_source == "estimated" and p.cpm == S.cpm_by_category["personal_finance"]
    p2 = forecast(ch, q, risk(ch), S, manual_price=50)
    assert p2.price_source == "manual" and p2.cpf == round(50 / (q.avg_views * S.follow_rate), 3)
    ch.historical_cpf = 0.4
    assert forecast(ch, q, risk(ch), S).cpf_source == "historical"


def test_fraud_discounts_expected_followers():
    ch = make_channel(views=[5000] * 30)  # flat views -> high risk
    q = quality(ch)
    from scout.models import Fraud

    clean = forecast(ch, q, Fraud(risk="low", score=0.0), S)
    flagged = forecast(ch, q, assess(ch, q, S), S)
    assert assess(ch, q, S).risk == "high"
    assert flagged.expected_followers < clean.expected_followers


def test_score_is_explainable_and_respects_limits(brief):
    ch = make_channel(price=500)
    q = quality(ch)
    f = risk(ch)
    sc = score(ch, Fit(score=0.9, method="lexical"), q, f, forecast(ch, q, f, S), brief, S)
    assert set(sc.components) == {"fit", "quality", "risk", "price"}
    assert abs(sum(sc.components.values()) - sc.score) < 0.05
    assert not sc.within_limits and "per-post limit" in sc.explanation


def test_budget_plan(brief):
    chans = []
    for i, price in enumerate([300, 150, 100, 80]):
        ch = make_channel(username=f"c{i}", price=price)
        q = quality(ch)
        f = risk(ch)
        chans.append(score(ch, Fit(score=0.8, method="lexical"), q, f, forecast(ch, q, f, S), brief, S))
    chans[0].within_limits = False
    spent = plan_budget(chans, 260)
    assert spent == 250 and [c.in_budget_plan for c in chans] == [False, True, True, False]
