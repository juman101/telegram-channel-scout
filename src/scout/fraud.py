"""Basic fraud flags. Each flag adds to a risk score and gives a reason a buyer can check."""

from __future__ import annotations

import statistics
from collections import Counter

from .config import Settings
from .models import Channel, Fraud, Quality


def subscriber_spikes(ch: Channel, s: Settings) -> list[tuple[str, float]]:
    """Days with an unusual jump in subscribers and no inbound mention nearby."""
    h = sorted(ch.subscriber_history, key=lambda p: p.day)
    if len(h) < 10:
        return []
    changes = [(h[i].day, (h[i].subscribers - h[i - 1].subscribers) / max(h[i - 1].subscribers, 1)) for i in range(1, len(h))]
    typical = statistics.median(abs(c) for _, c in changes) or 1e-4
    mention_days = {m.day for m in ch.inbound_mentions}
    out = []
    for day, c in changes:
        if c >= max(s.spike_min_jump, 8 * typical):
            near = any(abs((day - m).days) <= s.spike_mention_window_days for m in mention_days)
            if not near:
                out.append((day.isoformat(), c))
    return out


def assess(ch: Channel, q: Quality, s: Settings) -> Fraud:
    score, reasons = 0.0, []

    spikes = subscriber_spikes(ch, s)
    if spikes:
        day, jump = max(spikes, key=lambda x: x[1])
        score += 0.5
        reasons.append(f"subscribers jumped {jump:.0%} on {day} with no mentions by other channels")

    if q.view_cv is not None and q.view_cv < s.flat_views_cv:
        score += 0.5
        reasons.append(f"post views are nearly identical (variation {q.view_cv:.1%}); real audiences vary a lot")

    if q.er is not None and ch.subscribers >= 5000:
        if q.er < s.low_er:
            score += 0.45
            reasons.append(f"only {q.er:.1%} of {ch.subscribers:,} subscribers see a post")
        elif q.er < s.lowish_er:
            score += 0.2
            reasons.append(f"low reach for the size: {q.er:.1%} of subscribers see a post")
    if q.er is not None and q.er > 1.2:
        score += 0.3
        reasons.append(f"posts get more views than the channel has subscribers ({q.er:.0%})")

    sources = [p.forwarded_from for p in ch.posts if p.forwarded_from]
    if ch.posts and sources:
        farm = [x for x in sources if x in s.known_farms]
        top, top_n = Counter(sources).most_common(1)[0]
        share = len(sources) / len(ch.posts)
        if farm:
            score += 0.35
            reasons.append(f"{len(farm)} reposts from known promotion farms ({', '.join(sorted(set(farm)))})")
        elif share >= s.repost_share_flag and top_n / len(sources) > 0.5:
            score += 0.2
            reasons.append(f"{share:.0%} of posts are reposts, mostly from @{top}")
    if q.ad_share is not None and q.ad_share > 0.5:
        score += 0.15
        reasons.append(f"{q.ad_share:.0%} of posts are ads")

    score = min(score, 1.0)
    risk = "high" if score >= 0.5 else "medium" if score >= 0.25 else "low"
    return Fraud(risk=risk, score=round(score, 3), reasons=reasons)
