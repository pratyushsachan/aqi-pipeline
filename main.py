"""Command-line entry point:  python main.py [city]   (default: delhi)"""
import json
import sys

from pipeline.extract import CITIES
from pipeline.load import connect, get_daily_summary
from pipeline.run import run_pipeline

if __name__ == "__main__":
    city = sys.argv[1].lower() if len(sys.argv) > 1 else "delhi"
    if city not in CITIES:
        sys.exit(f"Unknown city '{city}'. Choose from: {', '.join(CITIES)}")

    report = run_pipeline(city)
    print(json.dumps(report, indent=2))

    conn = connect()
    print("\nDaily summary")
    for row in get_daily_summary(conn, city):
        print(row)
    conn.close()
