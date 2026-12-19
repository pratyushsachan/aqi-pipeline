"""Step 2 - Transform: clean the raw rows and add an AQI column."""
import numpy as np
import pandas as pd

# Indian CPCB breakpoints (ug/m3 -> AQI index), joined with straight lines.
# CPCB defines AQI on 24-hour averages; applying it to hourly values gives an
# approximate "right now" AQI, which is what the dashboard shows.
PM25_POINTS = ([0, 30, 60, 90, 120, 250, 380], [0, 50, 100, 200, 300, 400, 500])
PM10_POINTS = ([0, 50, 100, 250, 350, 430, 550], [0, 50, 100, 200, 300, 400, 500])

CATEGORIES = [
    (50, "Good"),
    (100, "Satisfactory"),
    (200, "Moderate"),
    (300, "Poor"),
    (400, "Very poor"),
    (500, "Severe"),
]

MAX_REASONABLE = 2000  # ug/m3; anything above is a sensor or API glitch


def aqi_category(aqi: float) -> str:
    for upper, name in CATEGORIES:
        if aqi <= upper:
            return name
    return "Severe"


def compute_aqi(pm25, pm10):
    """Worst (highest) sub-index of PM2.5 and PM10, rounded to a whole number."""
    sub25 = np.interp(pm25, *PM25_POINTS)
    sub10 = np.interp(pm10, *PM10_POINTS)
    return np.rint(np.maximum(sub25, sub10)).astype(int)


def transform(raw: pd.DataFrame, now=None):
    """Return (clean_df, stats). `stats` counts every row removed and why."""
    now = pd.Timestamp(now) if now is not None else pd.Timestamp.now(tz="Asia/Kolkata")
    now = now.tz_localize(None) if now.tzinfo else now

    df = raw.copy()
    stats = {"raw_rows": len(df)}

    df["ts"] = pd.to_datetime(df["ts"])

    # 1. Drop readings that have not happened yet (the API returns today's forecast hours).
    future = df["ts"] > now
    stats["future_dropped"] = int(future.sum())
    df = df[~future]

    # 2. Drop rows with no PM2.5 or PM10 value.
    missing = df["pm2_5"].isna() | df["pm10"].isna()
    stats["missing_dropped"] = int(missing.sum())
    df = df[~missing]

    # 3. Drop impossible values (negative or absurdly large).
    bad = (
        (df["pm2_5"] < 0) | (df["pm10"] < 0)
        | (df["pm2_5"] > MAX_REASONABLE) | (df["pm10"] > MAX_REASONABLE)
    )
    stats["invalid_dropped"] = int(bad.sum())
    df = df[~bad]

    # 4. Drop duplicate hours, keeping the first.
    dupes = df.duplicated(subset=["city", "ts"], keep="first")
    stats["duplicates_dropped"] = int(dupes.sum())
    df = df[~dupes]

    # 5. Other pollutants may be missing; keep the row but leave them empty.
    df = df.sort_values("ts").reset_index(drop=True)

    df["aqi"] = compute_aqi(df["pm2_5"].to_numpy(), df["pm10"].to_numpy())
    df["category"] = df["aqi"].map(aqi_category)

    stats["clean_rows"] = len(df)
    return df, stats
