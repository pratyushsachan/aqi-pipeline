import pytest
from fastapi.testclient import TestClient

import pipeline.run as run_module
from pipeline.sample import make_sample


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("AQI_DB_PATH", str(tmp_path / "api.db"))
    # Pretend the live API works, so tests never touch the network.
    monkeypatch.setattr(run_module, "extract", lambda city: make_sample(city))
    from api.index import LAST_RUN, app
    LAST_RUN.clear()
    return TestClient(app)


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_cities(client):
    names = [c["name"] for c in client.get("/api/cities").json()]
    assert len(names) == 6 and "Delhi" in names


def test_unknown_city_is_404(client):
    assert client.get("/api/dashboard?city=atlantis").status_code == 404
    assert client.post("/api/run?city=atlantis").status_code == 404


def test_dashboard_fills_itself_on_first_request(client):
    body = client.get("/api/dashboard?city=delhi").json()
    assert body["name"] == "Delhi"
    assert len(body["readings"]) > 50
    assert body["latest"]["aqi"] >= 0
    assert body["daily"] and "avg_aqi" in body["daily"][0]
    assert body["source"] == "live"


def test_run_reports_every_stage_and_is_repeatable(client):
    first = client.post("/api/run?city=mumbai").json()
    assert set(first) >= {"extract", "transform", "quality", "load", "duration_ms"}
    assert first["load"]["inserted"] > 0

    second = client.post("/api/run?city=mumbai").json()
    assert second["load"]["inserted"] == 0
    assert second["load"]["updated"] == first["load"]["loaded"]


def test_falls_back_to_sample_when_live_api_fails(client, monkeypatch):
    def boom(city):
        raise ConnectionError("no network")
    monkeypatch.setattr(run_module, "extract", boom)
    report = client.post("/api/run?city=delhi").json()
    assert report["source"] == "sample"
    assert "unreachable" in report["note"]
