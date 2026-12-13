"""Job runner: used by the API directly or by an RQ worker (`rq worker scout`)."""

from __future__ import annotations

import json
import os

from .config import Settings
from .models import Brief
from .pipeline import run
from .store import Store


def make_provider():
    name = os.environ.get("SCOUT_PROVIDER", "demo")
    if name == "tgstat":
        from .providers.tgstat import TGStatProvider

        return TGStatProvider()
    from .providers.demo import DemoProvider

    return DemoProvider()


def run_job(job_id: str, store: Store | None = None, provider=None) -> None:
    store = store or Store()
    job = store.get_job(job_id)
    store.update_job(job_id, status="running")
    try:
        result = run(Brief.model_validate(job["brief"]), provider or make_provider(), store,
                     Settings.load(os.environ.get("SCOUT_SETTINGS")))
        store.update_job(job_id, status="done", result=json.loads(result.model_dump_json()))
    except Exception as e:  # noqa: BLE001 - the error is stored on the job for the caller
        store.update_job(job_id, status="error", error=f"{type(e).__name__}: {e}"[:1000])
