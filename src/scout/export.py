"""Export a shortlist to CSV or Google Sheets."""

from __future__ import annotations

import csv
import io
import os

from .models import Shortlist

HEADER = ["rank", "username", "title", "score", "fit", "quality", "risk", "risk_reasons", "subscribers",
          "avg_views", "er", "price_per_post", "price_source", "cpm", "cpf", "cpf_source", "in_budget_plan", "explanation"]


def rows(sl: Shortlist) -> list[list]:
    out = [HEADER]
    for c in sl.channels:
        out.append([
            c.rank, f"@{c.username}", c.title, c.score, round(c.fit.score, 3), c.quality.score, c.fraud.risk,
            "; ".join(c.fraud.reasons), c.subscribers, round(c.quality.avg_views or 0), round(c.quality.er or 0, 4),
            c.price.price_per_post, c.price.price_source, c.price.cpm, c.price.cpf, c.price.cpf_source,
            "yes" if c.in_budget_plan else "", c.explanation,
        ])
    return out


def to_csv(sl: Shortlist) -> str:
    buf = io.StringIO()
    csv.writer(buf).writerows(rows(sl))
    return buf.getvalue()


def to_sheets(sl: Shortlist, spreadsheet_id: str, worksheet: str = "Scout shortlist",
              credentials_file: str | None = None) -> str:
    """Write the shortlist to a Google Sheet with a service account. Share the sheet with its email."""
    import gspread  # optional dependency: pip install scout[sheets]

    gc = gspread.service_account(filename=credentials_file or os.environ["GOOGLE_APPLICATION_CREDENTIALS"])
    sh = gc.open_by_key(spreadsheet_id)
    try:
        ws = sh.worksheet(worksheet)
        ws.clear()
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=worksheet, rows=len(sl.channels) + 10, cols=len(HEADER))
    ws.update(rows(sl), "A1")
    return ws.url


def to_html(sl: Shortlist) -> str:
    """A self-contained HTML report of the shortlist, for people rather than machines."""
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Scout shortlist</title></head>
<body style="margin:0;background:#f6f7f9">{report_fragment(sl)}</body></html>"""


def report_fragment(sl: Shortlist) -> str:
    """The report as an embeddable block with its styles scoped to .scout-report (used by the Tooldesk plugin)."""
    from html import escape

    b = sl.brief

    def bar(v: float, color: str) -> str:
        return f'<span class="bar"><span style="width:{max(0, min(v, 100)):.0f}%;background:{color}"></span></span>'

    rows_html = []
    for c in sl.channels:
        comp = c.components
        risk_cls = {"low": "ok", "medium": "warn", "high": "bad"}[c.fraud.risk]
        rows_html.append(f"""
<tr>
  <td class="num">{c.rank}</td>
  <td><b>@{escape(c.username)}</b><div class="muted">{escape(c.title)} &middot; {c.subscribers:,} subs</div></td>
  <td class="num"><b>{c.score:.1f}</b></td>
  <td>{bar(comp['fit'] / b_weight(sl, 'fit'), '#3b6fd8')} fit {c.fit.score:.0%}<br>
      {bar(comp['quality'] / b_weight(sl, 'quality'), '#2f9e6b')} quality {c.quality.score:.0%}<br>
      {bar(comp['price'] / b_weight(sl, 'price'), '#b07d12')} price</td>
  <td><span class="pill {risk_cls}">{c.fraud.risk}</span></td>
  <td class="num">${(c.price.price_per_post or 0):,.0f}<div class="muted">CPM ${(c.price.cpm or 0):.2f}</div></td>
  <td class="num">${(c.price.cpf or 0):.2f}<div class="muted">{c.price.cpf_source}</div></td>
  <td class="num">{'&#10003;' if c.in_budget_plan else ''}</td>
  <td class="why">{escape(c.explanation)}</td>
</tr>""")
    return f"""<div class="scout-report"><style>
.scout-report{{font:14px/1.45 -apple-system,Segoe UI,Roboto,sans-serif;color:#1d2433;background:#f6f7f9;margin:0;padding:24px}}
.scout-report h1{{margin:0 0 4px;font-size:22px}}
.scout-report .muted{{color:#5b6475;font-size:12px}}
.scout-report .cards{{display:flex;gap:12px;margin:16px 0;flex-wrap:wrap}}
.scout-report .card{{background:#fff;border:1px solid #dde1e8;border-radius:8px;padding:10px 14px;min-width:150px}}
.scout-report .card b{{display:block;font-size:20px}}
.scout-report table{{border-collapse:collapse;width:100%;background:#fff;border:1px solid #dde1e8}}
.scout-report th,.scout-report td{{padding:8px;border-bottom:1px solid #e8ebf0;vertical-align:top;text-align:left}}
.scout-report th{{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:#5b6475;background:#fafbfc}}
.scout-report .num{{text-align:right;white-space:nowrap}}
.scout-report .why{{font-size:12px;color:#39404f;max-width:460px}}
.scout-report .bar{{display:inline-block;width:70px;height:7px;background:#eef0f4;border-radius:4px;margin-right:4px;vertical-align:middle}}
.scout-report .bar span{{display:block;height:7px;border-radius:4px}}
.scout-report .pill{{padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600}}
.scout-report .ok{{background:#e3f4ea;color:#1f7a4d}}
.scout-report .warn{{background:#fff3d6;color:#9a6400}}
.scout-report .bad{{background:#fde7e5;color:#b3261e}}
</style>
<h1>Channel shortlist: {escape(b.product)}</h1>
<div class="muted">Audience: {escape(b.audience)} &middot; language {escape(b.language)}{' &middot; geo ' + escape(b.geo) if b.geo else ''}
 &middot; max ${b.max_price_per_post:,.0f}/post &middot; target CPF ${b.target_cpf:.2f}</div>
<div class="cards">
 <div class="card"><span class="muted">Shortlisted</span><b>{len(sl.channels)}</b></div>
 <div class="card"><span class="muted">Considered</span><b>{sl.considered}</b></div>
 <div class="card"><span class="muted">Excluded as high fraud risk</span><b>{sl.excluded.get('high_risk', 0)}</b></div>
 <div class="card"><span class="muted">Budget plan</span><b>${sl.budget_plan_total:,.0f} / ${b.total_budget:,.0f}</b></div>
 <div class="card"><span class="muted">Run time &middot; LLM cost</span><b>{sl.elapsed_seconds:.1f}s &middot; ${sl.llm_cost_usd:.2f}</b></div>
</div>
<table><tr><th>#</th><th>Channel</th><th>Score</th><th>What drove it</th><th>Risk</th><th>Price</th><th>CPF</th><th>Plan</th><th>Explanation</th></tr>
{''.join(rows_html)}
</table>
<h2 style="font-size:17px;margin:28px 0 8px">Excluded as high fraud risk ({len(sl.flagged)})</h2>
<table><tr><th>Channel</th><th>Fit</th><th>Reach</th><th>Why it was flagged</th></tr>
{''.join(f"<tr><td><b>@{escape(c.username)}</b><div class='muted'>{c.subscribers:,} subs</div></td><td class='num'>{c.fit.score:.0%}</td>"
         f"<td class='num'>{(c.quality.er or 0):.1%}</td><td class='why'>{'<br>'.join(escape(r) for r in c.fraud.reasons)}</td></tr>"
         for c in sl.flagged)}
</table></div>"""


def b_weight(sl: Shortlist, key: str) -> float:
    """Max possible contribution of a component, to draw its bar as a share of 100%."""
    from .config import Settings

    w = Settings().weights
    weights = {"fit": w.fit, "quality": w.quality, "risk": w.risk, "price": w.price}
    return weights[key] / sum(weights.values())
