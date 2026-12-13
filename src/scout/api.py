"""HTTP API: brief in, shortlist out.

    POST /shortlist          run now and return the shortlist (fine for small briefs)
    POST /jobs               queue a run, returns {"id": ...}
    GET  /jobs/{id}          status and result
    GET  /jobs/{id}/csv      result as CSV
    GET  /jobs/{id}/report   result as a readable HTML page
    POST /jobs/{id}/sheets   write result to a Google Sheet {"spreadsheet_id": "..."}

If SCOUT_API_KEY is set, every request needs the header X-API-Key.
If REDIS_URL is set, jobs go to an RQ queue (run `rq worker scout`); otherwise they run in-process.
"""

from __future__ import annotations

import hmac
import os

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel

from .config import Settings
from .export import to_csv, to_html, to_sheets
from .models import Brief, Shortlist
from .pipeline import run
from .store import Store
from .worker import make_provider, run_job


def require_key(x_api_key: str | None = Header(default=None)) -> None:
    expected = os.environ.get("SCOUT_API_KEY")
    if expected and not (x_api_key and hmac.compare_digest(x_api_key, expected)):
        raise HTTPException(401, "Missing or wrong X-API-Key")


class SheetsRequest(BaseModel):
    spreadsheet_id: str
    worksheet: str = "Scout shortlist"


def create_app(store: Store | None = None, provider=None) -> FastAPI:
    store = store or Store()
    app = FastAPI(title="Scout", version="0.1.0", dependencies=[Depends(require_key)])

    def get_provider():
        return provider or make_provider()

    @app.get("/health")
    def health():
        return {"ok": True, "cached_channels": store.channel_count()}

    @app.post("/shortlist", response_model=Shortlist)
    def shortlist(brief: Brief):
        return run(brief, get_provider(), store, Settings.load(os.environ.get("SCOUT_SETTINGS")))

    @app.post("/jobs", status_code=202)
    def create_job(brief: Brief, background: BackgroundTasks):
        jid = store.create_job(brief.model_dump())
        if os.environ.get("REDIS_URL"):
            from redis import Redis
            from rq import Queue

            Queue("scout", connection=Redis.from_url(os.environ["REDIS_URL"])).enqueue(run_job, jid, job_timeout=900)
        else:
            background.add_task(run_job, jid, store, provider)
        return {"id": jid, "status": "queued"}

    def job_or_404(jid: str) -> dict:
        job = store.get_job(jid)
        if not job:
            raise HTTPException(404, "No such job")
        return job

    @app.get("/jobs/{jid}")
    def get_job(jid: str):
        return job_or_404(jid)

    def result_of(jid: str) -> Shortlist:
        job = job_or_404(jid)
        if job["status"] != "done":
            raise HTTPException(409, f"Job is {job['status']}")
        return Shortlist.model_validate(job["result"])

    @app.get("/jobs/{jid}/csv", response_class=PlainTextResponse)
    def job_csv(jid: str):
        return PlainTextResponse(to_csv(result_of(jid)), media_type="text/csv")

    @app.get("/jobs/{jid}/report", response_class=HTMLResponse)
    def job_report(jid: str):
        return HTMLResponse(to_html(result_of(jid)))

    @app.post("/jobs/{jid}/sheets")
    def job_sheets(jid: str, req: SheetsRequest):
        return {"url": to_sheets(result_of(jid), req.spreadsheet_id, req.worksheet)}

    return app


app = None  # set by `scout serve`; uvicorn factory: scout.api:create_app
