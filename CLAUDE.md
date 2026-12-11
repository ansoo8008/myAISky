# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

myAISky is a FastAPI backend for an "AI Weather & Agent Monitoring Dashboard". It serves the dashboard page, a JSON weather endpoint backed by the Korea Meteorological Administration (기상청) ultra-short-term nowcast API, and a SQLite log store for weather readings. The repo has no README, tests, or linter config.

## Commands

Start the backend (Windows; run from anywhere, the script switches to the project root):

```
run.bat
```

`run.bat` needs `.venv` with dependencies installed. Equivalent manual command from the root:

```
.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

Setup:

```
py -m venv .venv
.venv\Scripts\pip install -r requirements.txt
set KMA_SERVICE_KEY=<Decoding key>    # optional; without it the API returns mock data
copy .env.example .env                 # then put the Decoding key in .env (.env is git-ignored; never commit the key)
```

- Dashboard: `http://localhost:8000/`
- `GET /api/weather` (query `nx`, `ny`, defaults 55/127): current reading. Live (KMA) readings are saved to `weather_logs` automatically; mock data is not saved. Falls back to mock data on failure.
- `POST /api/weather/logs`: fetches a real reading and stores it in SQLite. Returns 503 instead of storing mock data.
- `GET /api/weather/logs?limit=50`: stored logs, newest first.
- No test, lint, or build commands are configured. Verify by running the server and calling the endpoints with `curl`.

## Architecture

Layout:

- `backend/main.py`: FastAPI app. Defines routes and the `lifespan` hook that calls `database.init_db()`. Also mounts `frontend/` at `/static`.
- `backend/kma.py`: KMA client. `get_current_weather()` → `fetch_kma_nowcast()` → `WeatherResponse`. Any failure falls back to `_mock_weather()` with `source="mock"` and the error in `note`.
- `backend/database.py`: SQLite layer. `DB_PATH` is `backend/weather_logs.db`, created on startup. Table `weather_logs(id, temperature, condition, timestamp)`. Every query uses `?` parameter binding.
- `frontend/`: static dashboard. `index.html` is served by `GET /` as-is. `css/style.css` and `js/dashboard.js` are loaded from `/static/`. Images are in `frontend/images/` and referenced as `/static/images/...`.

Details that are easy to miss:

- Dashboard JS calls `/api/weather` on load and on "데이터 동기화". It keeps the last 24 temperatures in memory for the trend SVG and builds the report client-side. It does not write to SQLite.
- Mock responses are never stored. Only `source == "kma"` readings reach the DB.
- The KMA nowcast is published at :40 each hour, so `_nowcast_base_time()` uses the previous hour before minute 40.
- `status` comes from the precipitation type (`PTY_LABELS`) when it is raining. Otherwise it is the sky state from `getUltraSrtFcst` (`SKY_LABELS`); the nowcast itself has no sky field.
- The base URL is `https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0`. Endpoints are `getUltraSrtNcst` (nowcast, base :40) and `getUltraSrtFcst` (forecast, base HH30 published :45).
- Grid defaults to Seoul 55/127; `DEFAULT_LOCATION` is the label "서울". Changing `nx`/`ny` does not change the label.
- `weather_logs` has a unique index on `timestamp`. `timestamp` is the observation hour (`observed_at`, "YYYY-MM-DD HH:00"), so repeated calls in the same hour reuse the same row (`INSERT OR IGNORE`).
- The KMA service key must be the Decoding key. The Encoding key gets double-encoded by `requests` and fails.
- `KMA_SERVICE_KEY` is read from the environment first, then from the project-root `.env` via `_load_dotenv()` in `backend/kma.py` (no `python-dotenv` dependency). Existing environment variables win over `.env`. `.env.example` is the committed template.
- Git: `.gitattributes` forces CRLF on text files. `*.db`, `.venv/`, `__pycache__/`, and `.env` are ignored.
