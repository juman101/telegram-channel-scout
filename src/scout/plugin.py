"""Scout as a Tooldesk app (see the Tooldesk plugin contract)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import jinja2
from fastapi import APIRouter
from sqlalchemy import MetaData


@dataclass
class Setting:
    name: str
    label: str
    secret: bool = False
    help: str = ""
    required: bool = False


@dataclass
class Plugin:
    key: str
    name: str
    tagline: str
    description: str
    icon: str
    create_router: Callable[[jinja2.BaseLoader | None], APIRouter]
    metadata: MetaData
    nav: list[tuple[str, str]]
    settings: list[Setting] = field(default_factory=list)
    create_public_router: Callable[[], APIRouter] | None = None
    periodic: list[Callable] = field(default_factory=list)
    seed_demo: Callable | None = None


def _seed(ctx) -> None:
    from .models import Brief
    from .ui import run_brief

    run_brief(ctx, Brief(product="Expense tracking and budgeting app", topic="personal finance",
                         audience="Salaried professionals aged 22-40 in India", language="en", geo="IN",
                         keywords=["budget", "savings", "investing"], total_budget=1500, max_price_per_post=250,
                         target_cpf=0.6, shortlist_size=50))


def _router(loader):
    from .ui import create_router

    return create_router(loader)


def _metadata():
    from .ui_models import Base

    return Base.metadata


PLUGIN = Plugin(
    key="scout",
    name="Channel Scout",
    tagline="Find Telegram channels for ad campaigns, with fraud flags",
    description="Give a campaign brief; get a ranked shortlist of Telegram channels with topic fit, audience quality, "
                "fraud risk and reasons, CPM/CPF forecast and a budget plan.",
    icon="📡",
    create_router=_router,
    metadata=_metadata(),
    nav=[("Shortlists", "/"), ("New brief", "/new")],
    settings=[
        Setting("provider", "Data source", help="demo (synthetic channels) or tgstat"),
        Setting("tgstat_token", "TGStat API token", secret=True, help="Needed when the data source is tgstat"),
    ],
    seed_demo=_seed,
)
