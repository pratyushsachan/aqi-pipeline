"""FastAPI backend. Runs on Vercel as a serverless function, or locally with uvicorn."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pandas as pd  # noqa: E402
from fastapi import FastAPI, HTTPException, Query  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from pipeline.extract import CITIES  # noqa: E402
from pipeline.load import connect, get_daily_summary, get_readings  # noqa: E402
from pipeline.run import run_pipeline  # noqa: E402

app = FastAPI(
    title="Air Quality Pipeline API",
    description="Hourly air quality for Indian cities, cleaned and stored by a small ETL pipeline.",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

# Remembers the most recent pipeline report for each city (per server instance).
LAST_RUN: dict[str, dict] = {}


def _city_or_404(city: str) -> str:
    city = city.lower()
    if city not in CITIES:
        raise HTTPException(404, f"Unknown city '{city}'. Choose from: {', '.join(CITIES)}")
    return city


def _needs_refresh(city: str) -> bool:
    """True when this instance has no data for the city, or the data is over 3 hours old."""
    conn = connect()
    try:
        row = conn.execute("SELECT MAX(ts) AS latest FROM readings WHERE city = ?", (city,)).fetchone()
    finally:
        conn.close()
    if not row["latest"]:
        return True
    latest = pd.Timestamp(row["latest"])
    now = pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None)
    return (now - latest) > pd.Timedelta(hours=3)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/cities")
def cities():
    return [{"key": k, "name": v[0]} for k, v in CITIES.items()]


@app.get("/api/dashboard")
def dashboard(city: str = "delhi", hours: int = Query(72, ge=6, le=168)):
    """Everything the dashboard needs in one call."""
    city = _city_or_404(city)
    if _needs_refresh(city):
        LAST_RUN[city] = run_pipeline(city)

    conn = connect()
    try:
        readings = get_readings(conn, city, hours)
        summary = get_daily_summary(conn, city)
    finally:
        conn.close()

    run = LAST_RUN.get(city)
    return {
        "city": city,
        "name": CITIES[city][0],
        "source": run["source"] if run else "live",
        "note": run["note"] if run else None,
        "latest": readings[-1] if readings else None,
        "readings": readings,
        "daily": summary,
        "last_run": run,
    }


@app.post("/api/run")
def run(city: str = "delhi"):
    """Run the pipeline again now and return what happened at each stage."""
    city = _city_or_404(city)
    report = run_pipeline(city)
    LAST_RUN[city] = report
    return report


# Local development only: serve the frontend from /. On Vercel, public/ is served by the CDN.
_public = os.path.join(ROOT, "public")
if os.path.isdir(_public) and not os.environ.get("VERCEL"):
    app.mount("/", StaticFiles(directory=_public, html=True), name="public")
