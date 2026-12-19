"""Step 4 - Load into SQLite, safely: running the pipeline twice never creates duplicates."""
import os
import sqlite3

import pandas as pd


def default_db_path() -> str:
    # Tests (or you) can point the app at another file with AQI_DB_PATH.
    if os.environ.get("AQI_DB_PATH"):
        return os.environ["AQI_DB_PATH"]
    # Vercel's filesystem is read-only except /tmp.
    if os.environ.get("VERCEL"):
        return "/tmp/aqi.db"
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(here, "data", "aqi.db")


def connect(db_path: str | None = None) -> sqlite3.Connection:
    path = db_path or default_db_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS readings (
            city TEXT NOT NULL,
            ts TEXT NOT NULL,
            pm10 REAL,
            pm2_5 REAL,
            nitrogen_dioxide REAL,
            ozone REAL,
            aqi INTEGER,
            category TEXT,
            PRIMARY KEY (city, ts)
        )
        """
    )
    return conn


def _count(conn, city: str) -> int:
    return conn.execute("SELECT COUNT(*) FROM readings WHERE city = ?", (city,)).fetchone()[0]


def load(df: pd.DataFrame, city: str, conn: sqlite3.Connection) -> dict:
    """Upsert rows on (city, ts). Returns how many were new and how many were updated."""
    before = _count(conn, city)
    rows = [
        (
            r.city,
            r.ts.strftime("%Y-%m-%dT%H:%M"),
            None if pd.isna(r.pm10) else float(r.pm10),
            None if pd.isna(r.pm2_5) else float(r.pm2_5),
            None if pd.isna(r.nitrogen_dioxide) else float(r.nitrogen_dioxide),
            None if pd.isna(r.ozone) else float(r.ozone),
            int(r.aqi),
            r.category,
        )
        for r in df.itertuples()
    ]
    conn.executemany(
        """
        INSERT INTO readings (city, ts, pm10, pm2_5, nitrogen_dioxide, ozone, aqi, category)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (city, ts) DO UPDATE SET
            pm10 = excluded.pm10,
            pm2_5 = excluded.pm2_5,
            nitrogen_dioxide = excluded.nitrogen_dioxide,
            ozone = excluded.ozone,
            aqi = excluded.aqi,
            category = excluded.category
        """,
        rows,
    )
    conn.commit()
    after = _count(conn, city)
    inserted = after - before
    return {"loaded": len(rows), "inserted": inserted, "updated": len(rows) - inserted}


# ---------- read side (used by the API) ----------

def get_readings(conn, city: str, hours: int = 72) -> list[dict]:
    rows = conn.execute(
        """
        SELECT ts, pm10, pm2_5, nitrogen_dioxide, ozone, aqi, category
        FROM (SELECT * FROM readings WHERE city = ? ORDER BY ts DESC LIMIT ?)
        ORDER BY ts
        """,
        (city, hours),
    ).fetchall()
    return [dict(r) for r in rows]


def get_daily_summary(conn, city: str) -> list[dict]:
    rows = conn.execute(
        """
        SELECT
            substr(r.ts, 1, 10) AS date,
            ROUND(AVG(r.pm2_5), 1) AS avg_pm25,
            MAX(r.pm2_5) AS max_pm25,
            ROUND(AVG(r.pm10), 1) AS avg_pm10,
            CAST(ROUND(AVG(r.aqi)) AS INTEGER) AS avg_aqi,
            MAX(r.aqi) AS max_aqi,
            COUNT(*) AS hours,
            (SELECT substr(r2.ts, 12, 5) FROM readings r2
              WHERE r2.city = r.city AND substr(r2.ts, 1, 10) = substr(r.ts, 1, 10)
              ORDER BY r2.pm2_5 DESC LIMIT 1) AS worst_hour
        FROM readings r
        WHERE r.city = ?
        GROUP BY date
        ORDER BY date DESC
        """,
        (city,),
    ).fetchall()
    return [dict(r) for r in rows]
