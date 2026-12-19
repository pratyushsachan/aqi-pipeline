"""Fallback data used only when the live API cannot be reached.

The values are synthetic (a daily rush-hour pattern plus noise, with a few
deliberately bad rows) so the transform and quality steps still have something
realistic to clean. The API marks this data as source="sample".
"""
import hashlib

import numpy as np
import pandas as pd

# Rough typical PM2.5 level per city, just to make the sample look different.
BASE_PM25 = {
    "delhi": 140, "mumbai": 55, "bengaluru": 35,
    "kolkata": 95, "chennai": 45, "hyderabad": 50,
}


def make_sample(city_key: str, past_days: int = 3, now=None) -> pd.DataFrame:
    now = pd.Timestamp(now) if now is not None else pd.Timestamp.now(tz="Asia/Kolkata")
    end = now.tz_localize(None).floor("h") if now.tzinfo else now.floor("h")
    hours = pd.date_range(end=end, periods=past_days * 24 + 1, freq="h")

    seed = int(hashlib.md5(city_key.encode()).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)
    base = BASE_PM25.get(city_key, 60)

    hod = hours.hour.to_numpy()
    # Two peaks: morning (~9am) and night (~10pm), lowest in the afternoon.
    daily = 1 + 0.35 * np.exp(-((hod - 9) ** 2) / 8) + 0.55 * np.exp(-((hod - 22) ** 2) / 10) - 0.25 * np.exp(-((hod - 15) ** 2) / 12)
    pm25 = np.clip(base * daily * rng.normal(1, 0.08, len(hours)), 4, None)
    pm10 = pm25 * rng.normal(1.7, 0.1, len(hours))
    no2 = np.clip(rng.normal(35, 8, len(hours)) * daily, 3, None)
    ozone = np.clip(rng.normal(55, 15, len(hours)) * (1.2 - daily * 0.4), 5, None)

    df = pd.DataFrame({
        "ts": hours.strftime("%Y-%m-%dT%H:%M"),
        "pm10": pm10.round(1),
        "pm2_5": pm25.round(1),
        "nitrogen_dioxide": no2.round(1),
        "ozone": ozone.round(1),
    })
    df["city"] = city_key

    # A few messy rows so the cleaning step has real work to do.
    df.loc[5, ["pm2_5", "pm10"]] = np.nan          # missing reading
    df.loc[17, "pm2_5"] = -9.0                      # impossible negative value
    df = pd.concat([df, df.iloc[[30]]], ignore_index=True)  # duplicate hour
    return df
