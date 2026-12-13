"""Synthetic Telegram channels with fraud labels.

Everything here is made up: usernames, titles, posts and numbers. It exists so the whole
pipeline (discovery, scoring, fraud flags, pricing, ranking, API) runs and can be tested
without TGStat or Telegram credentials, and so fraud recall can be measured on known labels.
It says nothing about how well the flags work on real channels.
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta, timezone

from ..models import Brief, Channel, Post, SubscriberPoint
from .base import Provider

TODAY = date(2026, 12, 1)

NICHES: dict[str, dict] = {
    "personal_finance": {
        "cpm": 9.0,
        "words": ["budget", "savings", "investing", "mutual funds", "credit score", "expense tracker", "SIP",
                  "personal finance", "money habits", "emergency fund", "tax saving", "salary"],
        "titles": ["Money Mindset", "Smart Savings Daily", "Paisa Talks", "Budget Bites", "Wealth Weekly",
                   "Frugal Life", "Invest Simple", "Rupee Wise", "Coin Notes", "Finance Fridays"],
    },
    "crypto": {
        "cpm": 14.0,
        "words": ["bitcoin", "altcoins", "airdrop", "DeFi", "trading signals", "token", "wallet", "crypto news",
                  "staking", "market cap"],
        "titles": ["Crypto Pulse", "Altcoin Alerts", "DeFi Digest", "Chain Daily", "Moon Signals",
                   "Block Brief", "Token Talk", "Hodl Hub"],
    },
    "tech": {
        "cpm": 7.0,
        "words": ["programming", "python", "startups", "AI tools", "gadgets", "open source", "developer",
                  "cloud", "productivity apps", "SaaS"],
        "titles": ["Dev Digest", "Tech Bytes", "AI Tools Daily", "Code Corner", "Startup Signals",
                   "Gadget Grid", "Open Source Weekly", "Product Hunt Picks"],
    },
    "fitness": {
        "cpm": 5.0,
        "words": ["workout", "protein", "gym", "weight loss", "running", "yoga", "home workouts", "nutrition",
                  "muscle", "diet plan"],
        "titles": ["Fit Daily", "Gym Notes", "Run Club", "Lean Life", "Yoga Moments", "Protein Plan"],
    },
    "travel": {
        "cpm": 4.0,
        "words": ["flights", "hotels", "visa", "backpacking", "travel deals", "itinerary", "beaches", "budget travel"],
        "titles": ["Wander Deals", "Visa Easy", "Trip Notes", "Cheap Flights Club", "Backpack Life"],
    },
    "cooking": {
        "cpm": 3.5,
        "words": ["recipes", "baking", "dinner ideas", "vegetarian", "street food", "meal prep", "spices"],
        "titles": ["Kitchen Diaries", "Quick Recipes", "Spice Route", "Meal Prep Pro", "Bake House"],
    },
}

FARMS = ["promo_farm_1", "promo_farm_2", "boost_exchange", "sub4sub_hub"]
FRAUD_KINDS = ["bought_subscribers", "view_bots", "dead_audience", "repost_farm"]


def _slug(s: str) -> str:
    return "".join(c for c in s.lower().replace(" ", "_") if c.isalnum() or c == "_")


def _post_text(rng: random.Random, words: list[str], ad: bool) -> str:
    picks = rng.sample(words, k=min(3, len(words)))
    base = f"Today on {picks[0]}: what you should know about {picks[1]} and {picks[2]}."
    if ad:
        return "#ad Partner post. " + base + " Sign up with our link for a bonus."
    return base


def _make_channel(rng: random.Random, idx: int, niche: str, fraud_kind: str | None, organic_spike: bool,
                  hard: bool = False) -> Channel:
    spec = NICHES[niche]
    title = rng.choice(spec["titles"]) + ("" if idx % 3 else f" {idx}")
    username = _slug(title) if title.endswith(str(idx)) else f"{_slug(title)}_{idx}"
    lang = rng.choices(["en", "ru", "hi"], weights=[6, 2, 2])[0]
    country = rng.choices(["IN", "US", "RU", "ID"], weights=[5, 2, 2, 1])[0]
    subs_now = int(rng.lognormvariate(9.6, 0.9))  # median ~15k
    subs_now = max(800, min(subs_now, 900_000))
    er = rng.uniform(0.12, 0.35)  # healthy: 12-35% of subscribers see a post
    created = TODAY - timedelta(days=rng.randint(200, 2500))

    # Subscriber history: 90 days of steady organic growth.
    history, mentions_in = [], []
    start = subs_now / (1 + rng.uniform(0.02, 0.15))
    for d in range(90):
        day = TODAY - timedelta(days=89 - d)
        history.append([day, start + (subs_now - start) * d / 89 + rng.gauss(0, subs_now * 0.002)])

    def spike(at: int, jump: float) -> None:
        for p in history[at:]:
            p[1] *= 1 + jump
        scale = subs_now / history[-1][1]
        for p in history:
            p[1] *= scale

    if organic_spike:
        at = rng.randint(30, 80)
        spike(at, rng.uniform(0.15, 0.3))
        # Hard case: a real spike whose mention the data source never recorded.
        if not hard:
            mentions_in.append(SubscriberPoint(day=history[at][0], subscribers=0))
            mentions_in.append(SubscriberPoint(day=history[at - 1][0], subscribers=0))
    if hard and fraud_kind is None and not organic_spike:
        er = rng.uniform(0.05, 0.08)  # a real but tired audience: low reach without fraud

    posts_per_day = rng.uniform(0.6, 4.0)
    n_posts = 40
    ad_share = rng.uniform(0.05, 0.3)
    repost_sources: list[str | None] = [None] * n_posts

    if fraud_kind == "bought_subscribers":
        spike(rng.randint(40, 85), rng.uniform(0.07, 0.15) if hard else rng.uniform(0.6, 1.5))
        er = rng.uniform(0.08, 0.14) if hard else rng.uniform(0.03, 0.09)  # fake subscribers lower reach
    elif fraud_kind == "view_bots":
        er = rng.uniform(0.4, 0.9)
    elif fraud_kind == "dead_audience":
        subs_now = max(subs_now, rng.randint(60_000, 400_000))
        for p in history:
            p[1] = p[1] / history[-1][1] * subs_now
        er = rng.uniform(0.005, 0.03)
    elif fraud_kind == "repost_farm":
        farm_pool = [f"unknown_farm_{idx}"] if hard else FARMS  # hard case: a farm not on the known list
        for i in rng.sample(range(n_posts), k=rng.randint(10, 20)):
            repost_sources[i] = rng.choice(farm_pool)
        er = rng.uniform(0.06, 0.12)
        ad_share = rng.uniform(0.45, 0.7)

    avg_views = subs_now * er
    posts = []
    for i in range(n_posts):
        when = datetime.combine(TODAY, datetime.min.time(), tzinfo=timezone.utc) - timedelta(hours=i * 24 / posts_per_day)
        if fraud_kind == "view_bots":
            spread = 0.18 if hard else 0.015  # hard case: bots with some added jitter
            views = int(avg_views * rng.uniform(1 - spread, 1 + spread))
        else:
            views = int(avg_views * rng.lognormvariate(0, 0.35))
        ad = rng.random() < ad_share
        posts.append(Post(
            id=n_posts - i, date=when, text=_post_text(rng, spec["words"], ad), views=views,
            forwards=int(views * rng.uniform(0.002, 0.02)), is_ad=None,
            forwarded_from=repost_sources[i],
            mentions=[f"@{repost_sources[i]}"] if repost_sources[i] else [],
        ))

    real_views = avg_views * (0.05 if fraud_kind == "view_bots" else 1.0)
    price = None
    if rng.random() < 0.7:
        # Catalog price is set from the views a buyer sees, so fake views inflate it.
        price = round(avg_views / 1000 * spec["cpm"] * rng.uniform(0.7, 1.4), 2)
    hist_cpf = None
    if rng.random() < 0.15 and price:
        followers = real_views * rng.uniform(0.004, 0.012)
        hist_cpf = round(price / max(followers, 1), 2)

    keywords = rng.sample(spec["words"], k=4)
    return Channel(
        username=username,
        title=title,
        description=f"{title}: daily posts on {', '.join(keywords)}.",
        language=lang,
        country=country,
        category=niche,
        subscribers=int(subs_now),
        created=created,
        posts=posts,
        subscriber_history=[SubscriberPoint(day=d, subscribers=int(s)) for d, s in history],
        inbound_mentions=mentions_in,
        price_per_post=price,
        historical_cpf=hist_cpf,
        source="demo",
    )


def generate(n: int = 160, seed: int = 11, hard_share: float = 0.3) -> tuple[list[Channel], dict[str, str | None]]:
    """Channels and their labels: username -> fraud kind, or None for clean.

    About `hard_share` of channels are deliberately borderline (subtle fraud, or clean channels
    that look suspicious), so the measured recall and false-alarm rate are not trivially perfect.
    """
    rng = random.Random(seed)
    niches = list(NICHES)
    channels, labels = [], {}
    for i in range(n):
        niche = niches[i % len(niches)] if i % 4 else "personal_finance"
        fraud_kind = FRAUD_KINDS[i % len(FRAUD_KINDS)] if rng.random() < 0.22 else None
        organic = fraud_kind is None and rng.random() < 0.12  # real spikes that came from a mention
        ch = _make_channel(rng, i, niche, fraud_kind, organic, hard=rng.random() < hard_share)
        channels.append(ch)
        labels[ch.username] = fraud_kind
    return channels, labels


class DemoProvider(Provider):
    """Search and fetch over the synthetic catalogue, the same way the TGStat provider does."""

    name = "demo"

    def __init__(self, n: int = 400, seed: int = 11):
        self.channels, self.labels = generate(n, seed)
        self._by_name = {c.username: c for c in self.channels}

    def search(self, brief: Brief, limit: int = 300) -> list[str]:
        terms = {w.lower() for w in [brief.topic, *brief.keywords] for w in w.split()}
        out = []
        for c in self.channels:
            if brief.language and c.language != brief.language:
                continue
            text = f"{c.title} {c.description} {c.category}".lower().replace("_", " ")
            if any(t in text for t in terms):
                out.append(c.username)
        return out[:limit]

    def similar(self, username: str, limit: int = 20) -> list[str]:
        base = self._by_name.get(username)
        if not base:
            return []
        return [c.username for c in self.channels if c.category == base.category and c.username != username][:limit]

    def fetch(self, username: str) -> Channel | None:
        c = self._by_name.get(username)
        return c.model_copy(deep=True) if c else None
