"""Standalone web UI (no Tooldesk): one demo workspace, SQLite, seeded with a sample shortlist.

    uv run uvicorn scout.ui_app:create_app --factory --port 8806
"""

from __future__ import annotations

import os

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from .context import Context
from .plugin import PLUGIN
from .ui import create_router

PREFIX = "/app"


def create_app(database_url: str | None = None, seed: bool = True) -> FastAPI:
    engine = create_engine(database_url or os.environ.get("SCOUT_UI_DB", "sqlite:///scout-ui.db"))
    PLUGIN.metadata.create_all(engine)
    app = FastAPI(title="Channel Scout")

    def make_ctx(workspace_id: str, user: str, role: str) -> Context:
        db = Session(engine)
        return Context(workspace_id=workspace_id, user_id=user, user_email=f"{user}@demo.local", role=role, db=db,
                       base_url=PREFIX, settings={"provider": "demo"})

    app.state.dev_context_factory = lambda request: make_ctx(request.headers.get("x-demo-workspace", "demo"), "demo", "owner")
    app.state.dev_hook_context_factory = lambda ws, request: make_ctx(ws, "system", "system")
    app.include_router(create_router(None), prefix=PREFIX)

    @app.get("/")
    def root():
        return RedirectResponse(PREFIX + "/")

    if seed:
        from .ui_models import Run

        ctx = make_ctx("demo", "demo", "owner")
        if not ctx.db.query(Run).filter(Run.workspace_id == "demo").count():
            PLUGIN.seed_demo(ctx)
        ctx.db.close()
    return app
