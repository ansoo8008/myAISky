# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

myAISky is a FastAPI mini backend that serves an HTML dashboard ("AI Weather & Agent Monitoring Dashboard") and a JSON weather endpoint backed by the Korea Meteorological Administration (기상청) ultra-short-term nowcast API. It is currently at stage 1 (backend + base environment). The repo has no README, tests, linter config, or git repository yet.

## Commands

Windows PowerShell setup and run (from the project root):

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:KMA_API_KEY = "<Decoding key>"   # optional; without it the API returns mock data
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

- Dashboard: `http://localhost:8000/`
- API: `http://localhost:8000/api/weather` (optional query params `nx`, `ny` for the KMA grid; defaults 60, 127)
- No test, lint, or build commands are configured. Verify changes by running the server and hitting the endpoints with `curl`.

## Architecture

Everything lives in a single module, `app.py`:

- **Static images**: `images/` is mounted at `/images` via `StaticFiles`. The dashboard CSS references `url('/images/sky.jpg')`, so the path must stay under that prefix.
- **Dashboard HTML**: `HTML_PAGE` is a plain (non-f) string constant containing the full HTML, CSS, and JS. `GET /` returns it as-is. The JS calls `/api/weather` on load and on the "데이터 동기화" button, keeps the last 24 temperature samples in memory for the trend SVG, and builds the report text client-side. Use `textContent` or the numeric-only SVG strings when touching this code; the API values are not HTML-escaped.
- **Weather data flow**: `get_current_weather()` → `fetch_kma_nowcast()` (calls the KMA `getUltraSrtNcst` endpoint and returns a `{category: obsrValue}` dict) → builds a `WeatherResponse` pydantic model.
  - Any failure (missing `KMA_API_KEY`, network error, non-`00` `resultCode`) falls back to `_mock_weather()`, which sets `source="mock"` and puts the error text in `note`. The frontend shows this as a warning in the agent log.
  - The KMA nowcast is published at :40 each hour, so `_nowcast_base_time()` uses the previous hour before minute 40.
- **Status mapping**: the nowcast has no sky-condition field, so `status` is derived from the precipitation type (`PTY`) via `PTY_LABELS`.
- **Config**: the only runtime config is the `KMA_API_KEY` environment variable. The grid location is fixed to Seoul Jongno (`DEFAULT_LOCATION`) unless the caller passes `nx`/`ny`. The `location` label does not change with `nx`/`ny`.
- **Agent log panel**: placeholder only. It is client-side logging and has no backend counterpart yet.

## Notes

- The KMA service key must be the Decoding key; the Encoding key gets double-encoded by `requests` and fails.
- `.venv/`, `__pycache__/`, and `.env` are git-ignored (`.gitignore`).
