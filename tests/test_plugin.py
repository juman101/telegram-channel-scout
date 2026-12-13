from fastapi.testclient import TestClient

from scout.plugin import PLUGIN
from scout.ui_app import create_app


def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SCOUT_NO_LLM", "1")
    return TestClient(create_app(f"sqlite:///{tmp_path}/ui.db"))


def test_plugin_shape():
    assert PLUGIN.key == "scout" and all(t.startswith("scout_") for t in PLUGIN.metadata.tables)
    assert PLUGIN.nav and PLUGIN.seed_demo


def test_seeded_run_and_report(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    page = c.get("/app/")
    assert page.status_code == 200 and "Expense tracking" in page.text
    run = c.get("/app/runs/1")
    assert "scout-report" in run.text and "Excluded as high fraud risk" in run.text
    assert c.get("/app/runs/1/csv").text.startswith("rank,username")


def test_new_brief_via_form(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    r = c.post("/app/runs", data={"product": "Fitness app", "topic": "fitness", "audience": "gym goers",
                                   "keywords": "workout, gym", "total_budget": 500, "max_price_per_post": 100,
                                   "target_cpf": 0.5, "language": "en"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/app/runs/2"
    assert "Fitness app" in c.get("/app/runs/2").text


def test_workspace_isolation(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    assert c.get("/app/runs/1").status_code == 200
    other = {"x-demo-workspace": "other"}
    assert c.get("/app/runs/1", headers=other).status_code == 404
    assert c.get("/app/runs/1/csv", headers=other).status_code == 404
    assert "Expense tracking" not in c.get("/app/", headers=other).text


def test_json_api(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    r = c.post("/app/api/shortlist", json={"product": "x", "topic": "crypto", "audience": "traders", "keywords": ["bitcoin"],
                                           "total_budget": 300, "max_price_per_post": 100, "target_cpf": 1, "shortlist_size": 5})
    assert r.json()["status"] == "done" and len(r.json()["result"]["channels"]) <= 5
