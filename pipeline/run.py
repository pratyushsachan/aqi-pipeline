"""Runs the whole pipeline for one city: extract -> transform -> quality -> load."""
import time

from .extract import CITIES, extract
from .load import connect, load
from .quality import run_checks
from .sample import make_sample
from .transform import transform


def run_pipeline(city_key: str, db_path: str | None = None, use_sample: bool = False) -> dict:
    """Returns a report with row counts for every stage, so the UI can show them."""
    if city_key not in CITIES:
        raise KeyError(city_key)

    started = time.perf_counter()
    source = "live"
    note = None

    if use_sample:
        raw = make_sample(city_key)
        source = "sample"
    else:
        try:
            raw = extract(city_key)
        except Exception as exc:  # network down, API error, bad JSON...
            raw = make_sample(city_key)
            source = "sample"
            note = f"Live API unreachable ({type(exc).__name__}); showing sample data."

    clean, stats = transform(raw)
    checks = run_checks(clean)

    conn = connect(db_path)
    try:
        load_stats = load(clean, city_key, conn)
    finally:
        conn.close()

    return {
        "city": city_key,
        "source": source,
        "note": note,
        "extract": {"rows": stats["raw_rows"]},
        "transform": {
            "clean_rows": stats["clean_rows"],
            "future_dropped": stats["future_dropped"],
            "missing_dropped": stats["missing_dropped"],
            "invalid_dropped": stats["invalid_dropped"],
            "duplicates_dropped": stats["duplicates_dropped"],
        },
        "quality": {
            "checks": checks,
            "passed": sum(c["passed"] for c in checks),
            "total": len(checks),
        },
        "load": load_stats,
        "duration_ms": round((time.perf_counter() - started) * 1000),
    }
