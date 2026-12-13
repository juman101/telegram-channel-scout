"""Command line.

    scout run examples/brief.json --csv shortlist.csv     # demo data unless SCOUT_PROVIDER=tgstat
    scout eval-fraud                                        # recall/precision on the labelled demo set
    scout serve                                             # HTTP API on :8000
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def cmd_run(a) -> int:
    from .config import Settings
    from .export import to_csv
    from .models import Brief
    from .pipeline import run
    from .store import Store
    from .worker import make_provider

    brief = Brief.model_validate_json(Path(a.brief).read_text())
    sl = run(brief, make_provider(), Store(a.db) if a.db else None, Settings.load(a.settings),
             use_llm=False if a.no_llm else None)
    if a.json:
        Path(a.json).write_text(sl.model_dump_json(indent=2))
    if a.csv:
        Path(a.csv).write_text(to_csv(sl))
    if a.html:
        from .export import to_html

        Path(a.html).write_text(to_html(sl))
    print(f"{len(sl.channels)} channels shortlisted from {sl.considered} considered in {sl.elapsed_seconds}s "
          f"(excluded: {sl.excluded}); budget plan ${sl.budget_plan_total:,.0f} of ${brief.total_budget:,.0f}; "
          f"LLM cost ${sl.llm_cost_usd:.4f}")
    for c in sl.channels[: a.top]:
        print(f"{c.rank:>3}. @{c.username:<32} {c.score:5.1f}  fit {c.fit.score:.0%} ({c.fit.method})  "
              f"risk {c.fraud.risk:<6} ${c.price.price_per_post or 0:>6,.0f}/post  CPF ${c.price.cpf or 0:.2f}"
              f"{'  *plan' if c.in_budget_plan else ''}")
    return 0


def cmd_eval(a) -> int:
    from .evaluate import fraud_report
    from .providers.demo import generate

    channels, labels = generate(a.n, a.seed)
    r = fraud_report(channels, labels)
    print(json.dumps(r, indent=2, default=str) if a.verbose else json.dumps({k: v for k, v in r.items() if k not in ("missed", "false_alarms")}, indent=2))
    return 0


def cmd_serve(a) -> int:
    import uvicorn

    uvicorn.run("scout.api:create_app", factory=True, host=a.host, port=a.port)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="scout", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a brief")
    r.add_argument("brief")
    r.add_argument("--csv")
    r.add_argument("--json")
    r.add_argument("--html", help="write a readable HTML report")
    r.add_argument("--db", default=os.environ.get("DATABASE_URL"))
    r.add_argument("--settings")
    r.add_argument("--no-llm", action="store_true", help="lexical fit only")
    r.add_argument("--top", type=int, default=15)
    r.set_defaults(fn=cmd_run)
    e = sub.add_parser("eval-fraud", help="fraud flag recall on the labelled demo set")
    e.add_argument("--n", type=int, default=160)
    e.add_argument("--seed", type=int, default=11)
    e.add_argument("-v", "--verbose", action="store_true")
    e.set_defaults(fn=cmd_eval)
    s = sub.add_parser("serve", help="run the HTTP API")
    s.add_argument("--host", default="0.0.0.0")
    s.add_argument("--port", type=int, default=8000)
    s.set_defaults(fn=cmd_serve)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
