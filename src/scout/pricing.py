"""CPM and CPF forecast for one post in a channel."""

from __future__ import annotations

from .config import Settings
from .models import Channel, Fraud, Price, Quality


def forecast(ch: Channel, q: Quality, f: Fraud, s: Settings, manual_price: float | None = None) -> Price:
    if manual_price is not None:
        price, src = manual_price, "manual"
    elif ch.price_per_post is not None:
        price, src = ch.price_per_post, "catalog"
    elif q.avg_views:
        cpm = s.cpm_by_category.get(ch.category or "", s.default_cpm)
        price, src = round(q.avg_views / 1000 * cpm, 2), "estimated"
    else:
        price, src = None, "unknown"

    cpm = round(price / q.avg_views * 1000, 2) if price is not None and q.avg_views else None
    # Fake reach doesn't convert, so discount expected followers by fraud risk.
    real_reach = (q.avg_views or 0) * s.reach_discount.get(f.risk, 1.0)
    expected = real_reach * s.follow_rate if real_reach else None

    if ch.historical_cpf is not None:
        cpf, cpf_src = ch.historical_cpf, "historical"
    elif price is not None and expected:
        cpf, cpf_src = round(price / expected, 3), "estimated"
    else:
        cpf, cpf_src = None, "unknown"
    return Price(price_per_post=price, price_source=src, cpm=cpm,
                 expected_followers=round(expected, 1) if expected else None, cpf=cpf, cpf_source=cpf_src)
