from fastapi.testclient import TestClient

from scout.api import create_app
from scout.providers.demo import DemoProvider
from scout.store import Store

BRIEF = {"product": "Budget app", "topic": "personal finance", "audience": "salaried professionals",
         "language": "en", "keywords": ["budget", "savings"], "total_budget": 800, "max_price_per_post": 200,
         "target_cpf": 0.6, "shortlist_size": 20}


def client(tmp_path, monkeypatch, key=None):
    monkeypatch.setenv("SCOUT_NO_LLM", "1")
    monkeypatch.delenv("REDIS_URL", raising=False)
    if key:
        monkeypatch.setenv("SCOUT_API_KEY", key)
    else:
        monkeypatch.delenv("SCOUT_API_KEY", raising=False)
    return TestClient(create_app(Store(f"sqlite:///{tmp_path}/a.db"), DemoProvider()))


def test_shortlist_endpoint(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    r = c.post("/shortlist", json=BRIEF)
    assert r.status_code == 200
    body = r.json()
    assert len(body["channels"]) == 20 and body["channels"][0]["components"]


def test_job_flow_and_csv(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    jid = c.post("/jobs", json=BRIEF).json()["id"]
    job = c.get(f"/jobs/{jid}").json()  # background task has run by the time TestClient returns
    assert job["status"] == "done" and len(job["result"]["channels"]) == 20
    assert c.get(f"/jobs/{jid}/csv").text.startswith("rank,username")
    assert "Channel shortlist" in c.get(f"/jobs/{jid}/report").text
    assert c.get("/jobs/nope").status_code == 404


def test_api_key(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch, key="s3cret")
    assert c.get("/health").status_code == 401
    assert c.get("/health", headers={"X-API-Key": "s3cret"}).status_code == 200


def test_bad_brief_rejected(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    assert c.post("/shortlist", json={"product": "x"}).status_code == 422
