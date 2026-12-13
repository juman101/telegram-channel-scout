"""Channel quality metrics from posts and subscriber history."""

from __future__ import annotations

import re
import statistics
from datetime import date

from .models import Channel, Quality

AD_MARKERS = re.compile(r"(#ad\b|#реклама|\bреклама\b|\berid\b|\bsponsored\b|\bpartner post\b|#promo\b|#sponsored)", re.I)


def is_ad(text: str) -> bool:
    return bool(AD_MARKERS.search(text or ""))


def growth(history, days: int) -> float | None:
    if len(history) < 2:
        return None
    h = sorted(history, key=lambda p: p.day)
    end = h[-1]
    start = next((p for p in h if (end.day - p.day).days <= days), h[0])
    return (end.subscribers - start.subscribers) / start.subscribers if start.subscribers else None


def _band(x: float, lo: float, hi: float) -> float:
    """1 inside [lo, hi], falling linearly to 0 at half lo / double hi."""
    if lo <= x <= hi:
        return 1.0
    if x < lo:
        return max(0.0, (x - lo / 2) / (lo / 2))
    return max(0.0, 1 - (x - hi) / hi)


def quality(ch: Channel, today: date | None = None) -> Quality:
    views = [p.views for p in ch.posts if p.views is not None]
    notes: list[str] = []
    avg_views = statistics.median(views) if views else None
    er = avg_views / ch.subscribers if avg_views is not None and ch.subscribers else None
    err = None
    if views and ch.subscribers:
        err = statistics.mean(((p.views or 0) + (p.forwards or 0)) / ch.subscribers for p in ch.posts if p.views is not None)
    view_cv = statistics.pstdev(views) / statistics.mean(views) if len(views) >= 5 and statistics.mean(views) else None
    ads = [p.is_ad if p.is_ad is not None else is_ad(p.text) for p in ch.posts]
    ad_share = sum(ads) / len(ads) if ads else None
    posts_per_day = None
    if len(ch.posts) >= 2:
        dates = sorted(p.date for p in ch.posts)
        span = max((dates[-1] - dates[0]).total_seconds() / 86400, 1 / 24)
        posts_per_day = (len(dates) - 1) / span
    today = today or (max(p.day for p in ch.subscriber_history) if ch.subscriber_history else date.today())
    age_days = (today - ch.created).days if ch.created else None
    g30 = growth(ch.subscriber_history, 30)

    parts: list[tuple[float, float]] = []  # (weight, value 0..1)
    if er is not None:
        parts.append((0.4, min(er / 0.25, 1.0)))
        if er < 0.05:
            notes.append(f"low reach: {er:.1%} of subscribers see a post")
    if view_cv is not None:
        parts.append((0.15, _band(view_cv, 0.15, 0.7)))
    if ad_share is not None:
        parts.append((0.2, 1.0 if ad_share <= 0.3 else max(0.0, 1 - (ad_share - 0.3) / 0.4)))
        if ad_share > 0.4:
            notes.append(f"ad-heavy feed: {ad_share:.0%} of posts are ads")
    if posts_per_day is not None:
        parts.append((0.15, _band(posts_per_day, 0.3, 6.0)))
    if age_days is not None:
        parts.append((0.1, min(age_days / 180, 1.0)))
        if age_days < 90:
            notes.append(f"young channel: {age_days} days old")
    score = sum(w * v for w, v in parts) / sum(w for w, _ in parts) if parts else 0.0
    return Quality(avg_views=avg_views, er=er, err=err, view_cv=view_cv, ad_share=ad_share,
                   posts_per_day=posts_per_day, age_days=age_days, growth_30d=g30, score=round(score, 4), notes=notes)
