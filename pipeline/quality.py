"""Step 3 - Quality checks on the cleaned data, before it is loaded."""
import pandas as pd


def run_checks(df: pd.DataFrame, now=None) -> list[dict]:
    now = pd.Timestamp(now) if now is not None else pd.Timestamp.now(tz="Asia/Kolkata")
    now = now.tz_localize(None) if now.tzinfo else now
    checks = []

    def add(name, passed, detail):
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    if df.empty:
        add("Has data", False, "No rows left after cleaning")
        return checks

    nulls = int(df[["city", "ts", "pm2_5", "pm10", "aqi"]].isna().sum().sum())
    add("No missing key values", nulls == 0, f"{nulls} missing")

    dupes = int(df.duplicated(subset=["city", "ts"]).sum())
    add("No duplicate hours", dupes == 0, f"{dupes} duplicates")

    out_of_range = int(((df["pm2_5"] < 0) | (df["pm2_5"] > 2000)).sum())
    add("PM2.5 within 0-2000", out_of_range == 0, f"{out_of_range} out of range")

    expected = int((df["ts"].max() - df["ts"].min()) / pd.Timedelta(hours=1)) + 1
    gaps = expected - len(df)
    add("No gaps in hourly data", gaps == 0, f"{gaps} hours missing" if gaps else "Every hour present")

    age = (now - df["ts"].max()) / pd.Timedelta(hours=1)
    add("Data is fresh (under 6 hours old)", age <= 6, f"Latest reading is {age:.0f}h old")

    return checks
