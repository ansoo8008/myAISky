"""myAISky 백엔드: 대시보드 HTML 제공, 기상청 실측 조회, SQLite 기상 로그 적재.

실행 (프로젝트 루트에서): run.bat  또는  python -m uvicorn backend.main:app --reload
KMA_SERVICE_KEY (공공데이터포털 인증키)는 환경변수 또는 프로젝트 루트의 .env에서 읽는다. 환경변수가 우선한다.
"""

import logging
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend import database
from backend.kma import DEFAULT_NX, DEFAULT_NY, WeatherResponse, get_current_weather

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

# 주기 수집 간격(분). 기상청 실황은 매시 40분에 갱신되므로, 간격 내 재수집은 같은 시각 행을 재사용한다.
COLLECT_INTERVAL_MINUTES = 10

# uvicorn은 자체 로거만 설정하므로, 앱 로그(myAISky.*)가 콘솔에 보이도록 루트 로깅을 켠다.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("myAISky")

scheduler = BackgroundScheduler(daemon=True)


def collect_reading() -> None:
    """주기 작업: 실측값을 가져와 weather_logs에 저장한다. 샘플·캐시 응답은 저장하지 않는다."""
    weather = get_current_weather(DEFAULT_NX, DEFAULT_NY)
    if weather.source != "kma":
        logger.warning("주기 수집 건너뜀: 실측이 아님 (source=%s, note=%s)", weather.source, weather.note)
        return
    try:
        row = _store(weather)
        logger.info("주기 수집 저장: id=%s timestamp=%s", row.id, row.timestamp)
    except sqlite3.Error as exc:
        logger.error("주기 수집 DB 저장 실패: %s", exc)


@asynccontextmanager
async def lifespan(_: FastAPI):
    database.init_db()
    scheduler.add_job(
        collect_reading,
        "interval",
        minutes=COLLECT_INTERVAL_MINUTES,
        id="collect_reading",
        next_run_time=datetime.now().astimezone(),  # 시작 직후 한 번 실행
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    scheduler.start()
    logger.info("주기 수집 시작: %d분 간격", COLLECT_INTERVAL_MINUTES)
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="myAISky", version="0.3.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


def _store(weather: WeatherResponse) -> database.WeatherLog:
    """실측 데이터를 weather_logs에 저장하고 저장된 행을 반환한다."""
    return database.save_weather_reading(weather.temperature_c, weather.status, weather.observed_at)


@app.get("/")
def dashboard() -> FileResponse:
    """myAISky 대시보드 HTML을 반환한다."""
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/weather", response_model=WeatherResponse)
def api_weather(
    nx: int = Query(DEFAULT_NX, description="기상청 격자 X"),
    ny: int = Query(DEFAULT_NY, description="기상청 격자 Y"),
) -> WeatherResponse:
    """현재 기온과 날씨 상태를 JSON으로 반환한다.

    실측 데이터이면 같은 관측 시각 건이 없을 때 weather_logs에 자동 저장한다.
    """
    weather = get_current_weather(nx, ny)
    if weather.source == "kma":
        try:
            weather.saved_log_id = _store(weather).id
        except sqlite3.Error as exc:
            weather.note = f"DB 저장 실패: {exc}"
    return weather


@app.post("/api/weather/logs", response_model=database.WeatherLog, status_code=201)
def create_weather_log(
    nx: int = Query(DEFAULT_NX, description="기상청 격자 X"),
    ny: int = Query(DEFAULT_NY, description="기상청 격자 Y"),
) -> database.WeatherLog:
    """현재 기상 실측값을 조회해 SQLite에 저장하고 저장된 행을 반환한다.

    샘플(mock) 데이터는 실측값이 아니므로 저장하지 않고 503을 반환한다.
    """
    weather = get_current_weather(nx, ny)
    if weather.source != "kma":
        raise HTTPException(status_code=503, detail=f"실측 데이터를 가져오지 못해 저장하지 않았습니다: {weather.note}")
    return _store(weather)


@app.get("/api/weather/logs", response_model=list[database.WeatherLog])
def read_weather_logs(limit: int = Query(50, ge=1, le=500, description="최대 조회 건수")) -> list[database.WeatherLog]:
    """적재된 기상 로그를 최신순으로 조회한다."""
    return database.list_weather_logs(limit)
