"""Scout's web UI as a Tooldesk app: write a brief, run it, read the report, download CSV."""

from __future__ import annotations

import json

import jinja2
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from sqlalchemy import select

from .config import Settings
from .context import Context, get_context
from .export import report_fragment, to_csv
from .models import Brief, Shortlist
from .pipeline import run
from .ui_models import Run

NAV = [("Shortlists", "/"), ("New brief", "/new")]


def _provider(ctx: Context):
    if ctx.settings.get("provider") == "tgstat" and ctx.settings.get("tgstat_token"):
        from .providers.tgstat import TGStatProvider

        return TGStatProvider(token=ctx.settings["tgstat_token"])
    from .providers.demo import DemoProvider

    return DemoProvider()


def run_brief(ctx: Context, brief: Brief) -> Run:
    row = Run(workspace_id=ctx.workspace_id, created_by=ctx.user_id, product=brief.product[:300], brief=brief.model_dump())
    try:
        sl = run(brief, _provider(ctx), None, Settings())
        row.result = json.loads(sl.model_dump_json())
        row.shortlisted = len(sl.channels)
        row.llm_cost_usd = sl.llm_cost_usd
        ctx.meter("scout_run", 1, sl.llm_cost_usd)
    except Exception as e:  # noqa: BLE001 - shown to the user on the run page
        row.status, row.error = "error", f"{type(e).__name__}: {e}"[:1000]
    ctx.db.add(row)
    ctx.db.commit()
    ctx.audit("scout.run", {"run_id": row.id, "status": row.status})
    return row


def create_router(loader: jinja2.BaseLoader | None = None) -> APIRouter:
    loaders = [loader, jinja2.PackageLoader("scout")] if loader else [jinja2.PackageLoader("scout")]
    env = jinja2.Environment(loader=jinja2.ChoiceLoader(loaders), autoescape=True)
    r = APIRouter()

    def page(request: Request, ctx: Context, name: str, **kw) -> HTMLResponse:
        nav = [(label, ctx.base_url + path) for label, path in NAV]
        csrf = ctx.extra.get("csrf_input") or getattr(request.state, "csrf_input", None)
        if csrf:
            kw["csrf_input"] = csrf  # Tooldesk hands its CSRF helper over this way
        return HTMLResponse(env.get_template(name).render(request=request, ctx=ctx, nav=nav, app_name="Channel Scout", **kw))

    def get_run(ctx: Context, run_id: int) -> Run:
        row = ctx.db.scalar(select(Run).where(Run.id == run_id, Run.workspace_id == ctx.workspace_id))
        if not row:
            raise HTTPException(404, "No such shortlist")
        return row

    @r.get("/static/ui.css")
    def css():
        from importlib.resources import files

        return PlainTextResponse(files("scout").joinpath("static/ui.css").read_text(), media_type="text/css")

    @r.get("/", response_class=HTMLResponse)
    def index(request: Request, ctx: Context = Depends(get_context)):
        runs = ctx.db.scalars(select(Run).where(Run.workspace_id == ctx.workspace_id).order_by(Run.id.desc()).limit(100)).all()
        return page(request, ctx, "scout/index.html", runs=runs)

    @r.get("/new", response_class=HTMLResponse)
    def new(request: Request, ctx: Context = Depends(get_context)):
        return page(request, ctx, "scout/new.html", error=None, form={})

    @r.post("/runs")
    def create(request: Request, ctx: Context = Depends(get_context), product: str = Form(...), topic: str = Form(...),
               audience: str = Form(...), language: str = Form("en"), geo: str = Form(""), keywords: str = Form(""),
               total_budget: float = Form(...), max_price_per_post: float = Form(...), target_cpf: float = Form(...),
               shortlist_size: int = Form(50)):
        form = dict(product=product, topic=topic, audience=audience, language=language, geo=geo, keywords=keywords,
                    total_budget=total_budget, max_price_per_post=max_price_per_post, target_cpf=target_cpf,
                    shortlist_size=shortlist_size)
        try:
            brief = Brief(product=product, topic=topic, audience=audience, language=language or "en", geo=geo or None,
                          keywords=[k.strip() for k in keywords.split(",") if k.strip()], total_budget=total_budget,
                          max_price_per_post=max_price_per_post, target_cpf=target_cpf, shortlist_size=shortlist_size)
        except ValueError as e:
            return page(request, ctx, "scout/new.html", error=str(e), form=form)
        row = run_brief(ctx, brief)
        return RedirectResponse(f"{ctx.base_url}/runs/{row.id}", status_code=303)

    @r.get("/runs/{run_id}", response_class=HTMLResponse)
    def show(run_id: int, request: Request, ctx: Context = Depends(get_context)):
        row = get_run(ctx, run_id)
        report = report_fragment(Shortlist.model_validate(row.result)) if row.result else None
        return page(request, ctx, "scout/run.html", run=row, report=report)

    @r.get("/runs/{run_id}/csv", response_class=PlainTextResponse)
    def csv(run_id: int, ctx: Context = Depends(get_context)):
        row = get_run(ctx, run_id)
        if not row.result:
            raise HTTPException(409, "This run has no result")
        return PlainTextResponse(to_csv(Shortlist.model_validate(row.result)), media_type="text/csv",
                                 headers={"content-disposition": f'attachment; filename="shortlist-{run_id}.csv"'})

    @r.post("/api/shortlist")
    def api_shortlist(brief: Brief, ctx: Context = Depends(get_context)):
        row = run_brief(ctx, brief)
        return {"id": row.id, "status": row.status, "error": row.error, "result": row.result}

    @r.get("/api/runs/{run_id}")
    def api_run(run_id: int, ctx: Context = Depends(get_context)):
        row = get_run(ctx, run_id)
        return {"id": row.id, "status": row.status, "brief": row.brief, "result": row.result, "error": row.error}

    return r
