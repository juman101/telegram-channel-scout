"""Combine fit, quality, fraud risk and price into one configurable score, then plan the budget."""

from __future__ import annotations

from .config import Settings
from .models import Brief, Channel, Fit, Fraud, Price, Quality, ScoredChannel


def price_score(p: Price, brief: Brief) -> float:
    if p.cpf is None or p.cpf <= 0:
        return 0.3  # unknown price: neutral-low, so priced channels win ties
    return min(brief.target_cpf / p.cpf, 1.0)


def explain(ch: Channel, fit: Fit, q: Quality, f: Fraud, p: Price, brief: Brief, within: bool) -> str:
    bits = []
    fit_txt = f"Fit {fit.score:.0%}" + (f" ({fit.topic}: {fit.reason})" if fit.reason else f" ({fit.method} match)")
    bits.append(fit_txt + ".")
    if q.er is not None:
        bits.append(f"Reach {q.er:.0%} of {ch.subscribers:,} subscribers (~{q.avg_views:,.0f} views/post).")
    if q.notes:
        bits.append("Quality notes: " + "; ".join(q.notes) + ".")
    bits.append(f"Fraud risk {f.risk}" + (": " + "; ".join(f.reasons) + "." if f.reasons else "."))
    if p.price_per_post is not None:
        cpf = f"CPF ${p.cpf:.2f} ({p.cpf_source})" if p.cpf is not None else "CPF unknown"
        bits.append(f"Price ${p.price_per_post:,.0f}/post ({p.price_source}), CPM ${p.cpm or 0:.2f}, {cpf} vs target ${brief.target_cpf:.2f}.")
    if not within:
        bits.append(f"Over the ${brief.max_price_per_post:,.0f} per-post limit.")
    return " ".join(bits)


def score(ch: Channel, fit: Fit, q: Quality, f: Fraud, p: Price, brief: Brief, s: Settings) -> ScoredChannel:
    w = s.weights
    parts = {
        "fit": w.fit * fit.score,
        "quality": w.quality * q.score,
        "risk": w.risk * (1 - f.score),
        "price": w.price * price_score(p, brief),
    }
    total = sum(parts.values()) / (w.fit + w.quality + w.risk + w.price) * 100
    within = p.price_per_post is None or p.price_per_post <= brief.max_price_per_post
    return ScoredChannel(
        username=ch.username, title=ch.title, subscribers=ch.subscribers, score=round(total, 2),
        fit=fit, quality=q, fraud=f, price=p, within_limits=within,
        components={k: round(v * 100 / (w.fit + w.quality + w.risk + w.price), 2) for k, v in parts.items()},
        explanation=explain(ch, fit, q, f, p, brief, within),
    )


def plan_budget(ranked: list[ScoredChannel], budget: float) -> float:
    """Mark the best-scoring channels that fit in the budget, in rank order. Returns the planned spend."""
    spent = 0.0
    for c in ranked:
        price = c.price.price_per_post
        if price is None or not c.within_limits:
            continue
        if spent + price <= budget:
            c.in_budget_plan = True
            spent += price
    return round(spent, 2)
