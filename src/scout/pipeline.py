"""Brief in, ranked shortlist out: discover -> fetch (cached) -> fit -> quality -> fraud -> price -> rank."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

from . import fit as fitmod
from .config import Settings
from .fraud import assess
from .metrics import quality
from .models import Brief, Channel, Shortlist
from .pricing import forecast
from .providers.base import Provider
from .ranking import plan_budget, score
from .store import Store


def discover(provider: Provider, brief: Brief, s: Settings, fetch) -> list[Channel]:
    """Search, then expand through similar channels and the channels that candidates repost."""
    names = list(dict.fromkeys(provider.search(brief)))
    channels = [c for c in _fetch_many(names, fetch) if c]
    seen = {c.username for c in channels}
    extra: list[str] = []
    for c in channels[: s.expand_similar_from]:
        extra += provider.similar(c.username)
        extra += [p.forwarded_from for p in c.posts if p.forwarded_from]
    extra = [u for u in dict.fromkeys(extra) if u and u not in seen and u not in s.known_farms]
    channels += [c for c in _fetch_many(extra, fetch) if c]
    return channels


def _fetch_many(names: list[str], fetch) -> list[Channel | None]:
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(fetch, names))


def run(brief: Brief, provider: Provider, store: Store | None = None, settings: Settings | None = None,
        manual_prices: dict[str, float] | None = None, use_llm: bool | None = None, llm_client=None) -> Shortlist:
    started = time.monotonic()
    s = settings or Settings()
    manual_prices = manual_prices or {}

    def fetch(username: str) -> Channel | None:
        if store:
            cached = store.get_channel(username, s.cache_ttl_hours)
            if cached:
                return cached
        ch = provider.fetch(username)
        if ch and store:
            store.put_channel(ch)
        return ch

    channels = discover(provider, brief, s, fetch)
    excluded = {"language": 0, "high_risk": 0, "over_price_limit": 0}
    if brief.language:
        before = len(channels)
        channels = [c for c in channels if not c.language or c.language == brief.language]
        excluded["language"] = before - len(channels)

    fits = fitmod.lexical(brief, channels)
    cost = 0.0
    if use_llm is None:
        use_llm = fitmod.llm_available()
    if use_llm and channels:
        top = sorted(channels, key=lambda c: fits[c.username].score, reverse=True)[: s.llm_fit_top_n]
        llm_fits, cost = fitmod.with_llm(brief, top, s.llm_batch_size, client=llm_client)
        fits.update(llm_fits)

    scored, flagged = [], []
    for c in channels:
        q = quality(c)
        f = assess(c, q, s)
        p = forecast(c, q, f, s, manual_prices.get(c.username))
        sc = score(c, fits[c.username], q, f, p, brief, s)
        if s.exclude_high_risk and f.risk == "high":
            excluded["high_risk"] += 1
            flagged.append(sc)
            continue
        if not sc.within_limits:
            excluded["over_price_limit"] += 1
            continue
        scored.append(sc)

    scored.sort(key=lambda x: x.score, reverse=True)
    shortlist = scored[: brief.shortlist_size]
    for i, c in enumerate(shortlist, start=1):
        c.rank = i
    planned = plan_budget(shortlist, brief.total_budget)
    return Shortlist(brief=brief, channels=shortlist, considered=len(channels) + excluded["language"],
                     excluded=excluded, flagged=sorted(flagged, key=lambda x: -x.fit.score), budget_plan_total=planned,
                     elapsed_seconds=round(time.monotonic() - started, 2), llm_cost_usd=round(cost, 4))
