"""Step 1 - Extract: pull hourly air quality readings from the Open-Meteo API."""
import pandas as pd
import requests

URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

# key -> (display name, latitude, longitude)
CITIES = {
    "delhi": ("Delhi", 28.6139, 77.2090),
    "mumbai": ("Mumbai", 19.0760, 72.8777),
    "bengaluru": ("Bengaluru", 12.9716, 77.5946),
    "kolkata": ("Kolkata", 22.5726, 88.3639),
    "chennai": ("Chennai", 13.0827, 80.2707),
    "hyderabad": ("Hyderabad", 17.3850, 78.4867),
}

POLLUTANTS = ["pm10", "pm2_5", "nitrogen_dioxide", "ozone"]


def extract(city_key: str, past_days: int = 3, timeout: int = 20) -> pd.DataFrame:
    """Return one row per hour for the city. Raises on network or HTTP errors."""
    name, lat, lon = CITIES[city_key]
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(POLLUTANTS),
        "past_days": past_days,
        "forecast_days": 1,
        "timezone": "Asia/Kolkata",
    }
    resp = requests.get(URL, params=params, timeout=timeout)
    resp.raise_for_status()
    hourly = resp.json()["hourly"]
    df = pd.DataFrame(hourly).rename(columns={"time": "ts"})
    df["city"] = city_key
    return df
