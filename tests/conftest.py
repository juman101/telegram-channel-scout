from datetime import date, datetime, timedelta, timezone

import pytest

from scout.models import Brief, Channel, Post, SubscriberPoint


@pytest.fixture
def brief():
    return Brief(product="Budgeting app", topic="personal finance", audience="young professionals in India",
                 language="en", geo="IN", keywords=["budget", "savings"], total_budget=500,
                 max_price_per_post=200, target_cpf=0.6, shortlist_size=50)


def make_channel(username="clean", subs=20000, views=None, history=None, forwards_from=None, texts=None,
                 mentions=None, price=100.0, created=date(2024, 1, 1)) -> Channel:
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    views = views or [3000 + (i * 397) % 2500 for i in range(30)]
    posts = [Post(id=i, date=now - timedelta(hours=12 * i), text=(texts[i] if texts else "budget tips and savings"),
                  views=v, forwards=20, forwarded_from=(forwards_from[i] if forwards_from else None))
             for i, v in enumerate(views)]
    if history is None:
        history = [int(subs * (0.9 + 0.1 * d / 89)) for d in range(90)]
    hist = [SubscriberPoint(day=date(2026, 12, 1) - timedelta(days=89 - d), subscribers=s) for d, s in enumerate(history)]
    return Channel(username=username, title=username.title(), description="Personal finance tips", language="en",
                   category="personal_finance", subscribers=subs, created=created, posts=posts,
                   subscriber_history=hist, inbound_mentions=mentions or [], price_per_post=price, source="test")


class FakeLLM:
    """Stands in for anthropic.Anthropic(): returns a fixed fit for every channel it is shown."""

    def __init__(self, fit=80):
        self.fit, self.calls = fit, 0
        self.beta = self
        self.messages = self

    def parse(self, **kw):
        from types import SimpleNamespace

        from scout.fit import _Batch, _Judgement

        self.calls += 1
        text = kw["messages"][0]["content"]
        names = [line[1:] for line in text.splitlines() if line.startswith("@")]
        out = _Batch(channels=[_Judgement(username=n, topic="personal finance", fit=self.fit, reason="posts about budgeting")
                               for n in names])
        return SimpleNamespace(stop_reason="end_turn", parsed_output=out, model="claude-opus-5-5",
                               usage=SimpleNamespace(input_tokens=10_000, output_tokens=1_000))
