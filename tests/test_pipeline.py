import numpy as np
import pandas as pd

from pipeline.load import connect, load
from pipeline.quality import run_checks
from pipeline.sample import make_sample
from pipeline.transform import aqi_category, compute_aqi, transform

NOW = pd.Timestamp("2026-12-19 12:00")


def make_df(rows):
    return pd.DataFrame(rows, columns=["ts", "pm10", "pm2_5", "nitrogen_dioxide", "ozone", "city"])


def test_transform_removes_each_kind_of_bad_row():
    raw = make_df([
        ["2026-12-19T08:00", 100, 50, 20, 30, "delhi"],   # good
        ["2026-12-19T09:00", 110, 55, 20, 30, "delhi"],   # good
        ["2026-12-19T09:00", 110, 55, 20, 30, "delhi"],   # duplicate hour
        ["2026-12-19T10:00", np.nan, np.nan, 20, 30, "delhi"],  # missing
        ["2026-12-19T11:00", 100, -5, 20, 30, "delhi"],   # negative
        ["2026-12-19T18:00", 100, 50, 20, 30, "delhi"],   # in the future
    ])
    clean, stats = transform(raw, now=NOW)
    assert len(clean) == 2
    assert stats["raw_rows"] == 6
    assert stats["future_dropped"] == 1
    assert stats["missing_dropped"] == 1
    assert stats["invalid_dropped"] == 1
    assert stats["duplicates_dropped"] == 1
    assert stats["clean_rows"] == 2


def test_aqi_matches_breakpoints():
    assert list(compute_aqi(np.array([0, 30, 60, 90]), np.array([0, 0, 0, 0]))) == [0, 50, 100, 200]


def test_aqi_uses_the_worse_of_pm25_and_pm10():
    # PM2.5 alone would be 50, but PM10 of 250 pushes the index to 200.
    assert compute_aqi(np.array([30]), np.array([250]))[0] == 200


def test_aqi_is_capped_at_500():
    assert compute_aqi(np.array([900]), np.array([900]))[0] == 500


def test_categories():
    assert aqi_category(40) == "Good"
    assert aqi_category(100) == "Satisfactory"
    assert aqi_category(150) == "Moderate"
    assert aqi_category(250) == "Poor"
    assert aqi_category(350) == "Very poor"
    assert aqi_category(450) == "Severe"


def test_quality_checks_pass_on_clean_continuous_data():
    raw = make_df([[f"2026-12-19T{h:02d}:00", 100, 50, 20, 30, "delhi"] for h in range(8, 12)])
    clean, _ = transform(raw, now=NOW)
    checks = run_checks(clean, now=NOW)
    assert all(c["passed"] for c in checks)


def test_quality_check_finds_a_gap():
    raw = make_df([
        ["2026-12-19T08:00", 100, 50, 20, 30, "delhi"],
        ["2026-12-19T11:00", 100, 50, 20, 30, "delhi"],
    ])
    clean, _ = transform(raw, now=NOW)
    gap = next(c for c in run_checks(clean, now=NOW) if "gaps" in c["name"])
    assert gap["passed"] is False


def test_quality_check_flags_stale_data():
    raw = make_df([["2026-12-19T01:00", 100, 50, 20, 30, "delhi"]])
    clean, _ = transform(raw, now=NOW)
    fresh = next(c for c in run_checks(clean, now=NOW) if "fresh" in c["name"])
    assert fresh["passed"] is False


def test_load_is_idempotent(tmp_path):
    clean, _ = transform(make_sample("delhi", now=NOW), now=NOW)
    conn = connect(str(tmp_path / "t.db"))

    first = load(clean, "delhi", conn)
    second = load(clean, "delhi", conn)

    assert first["inserted"] == len(clean) and first["updated"] == 0
    assert second["inserted"] == 0 and second["updated"] == len(clean)
    count = conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
    assert count == len(clean)
    conn.close()
