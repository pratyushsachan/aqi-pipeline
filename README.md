# Air Quality Pipeline

A small data engineering project in Python. It collects hourly air quality readings for six Indian cities, cleans them, checks their quality, stores them in a database, and shows them on a live dashboard.

**Live demo:** _add your Vercel link here_

## What it does

1. **Extract**: fetches hourly PM2.5, PM10, nitrogen dioxide and ozone from the free [Open-Meteo Air Quality API](https://open-meteo.com/en/docs/air-quality-api).
2. **Transform**: removes missing, impossible, duplicate and not-yet-happened rows, then calculates an AQI using Indian CPCB breakpoints.
3. **Check**: runs data quality checks (no missing values, no duplicates, values in range, no gaps in the hours, data is fresh).
4. **Load**: saves to SQLite with an upsert on `(city, ts)`, so running the pipeline again never creates duplicate rows.
5. **Serve**: a FastAPI backend exposes the data, and a plain HTML/CSS/JS dashboard shows it. Pressing **Run pipeline** on the page runs the real pipeline and shows the row counts at each step.

If the live API is unreachable, the pipeline falls back to clearly labelled sample data, and the dashboard says so.

## Tech

Python, Pandas, NumPy, SQLite, FastAPI, pytest, vanilla JavaScript (SVG chart, no libraries), Vercel.

## Project layout

```
pipeline/    extract.py, transform.py, quality.py, load.py, run.py, sample.py
api/         index.py        FastAPI app (also the Vercel serverless function)
public/      index.html, style.css, app.js
tests/       test_pipeline.py, test_api.py
main.py      run the pipeline from the command line
vercel.json  Vercel routing
```

## Run it locally

```bash
python -m venv venv
venv\Scripts\activate            # Mac/Linux: source venv/bin/activate
pip install -r requirements-dev.txt

python main.py delhi             # run the pipeline once and print a report
uvicorn api.index:app --reload   # dashboard at http://127.0.0.1:8000
pytest                           # run the tests
```

## API

| Method | Path | What it returns |
|---|---|---|
| GET | `/api/cities` | The six supported cities |
| GET | `/api/dashboard?city=delhi&hours=72` | Latest reading, hourly readings, daily summary |
| POST | `/api/run?city=delhi` | Runs the pipeline and reports every stage |
| GET | `/api/health` | `{"status": "ok"}` |

Interactive docs are at `/api/docs`.

## Deploy to Vercel

1. Push this folder to a GitHub repository.
2. On [vercel.com](https://vercel.com), choose **Add New > Project** and import the repository.
3. Leave the framework preset as **Other** and click **Deploy**.

Vercel serves `public/` as the website and runs `api/index.py` as the backend. The database lives in `/tmp` on Vercel, so it is rebuilt from the API when the function starts. That is fine for a demo; for permanent storage, swap SQLite for a hosted Postgres database such as Neon.

## Design decisions worth knowing

- **Idempotent loads.** The primary key is `(city, ts)` and rows are upserted, so reruns update instead of duplicating.
- **Quality checks are reported, not hidden.** A failed check (for example a gap after bad rows were removed) shows up as "Fail" on the dashboard.
- **Hourly AQI is an estimate.** CPCB defines AQI on 24-hour averages; this project applies the same breakpoints to hourly values.

## Ideas for next steps

- Schedule the pipeline hourly with GitHub Actions or Airflow
- Store history in Postgres (Neon) so data builds up over weeks
- Add a data quality report table and alerting
- Add more pollutants and a forecast comparison
