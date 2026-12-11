"""myAISky 백엔드: 대시보드 HTML 제공, 기상 API, SQLite 기상 로그 적재.

실행 (프로젝트 루트에서): run.bat  또는  python -m uvicorn backend.main:app --reload
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend import database
from backend.kma import DEFAULT_NX, DEFAULT_NY, WeatherResponse, get_current_weather

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(_: FastAPI):
    database.init_db()
    yield


app = FastAPI(title="myAISky", version="0.2.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/")
def dashboard() -> FileResponse:
    """myAISky 대시보드 HTML을 반환한다."""
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/weather", response_model=WeatherResponse)
def api_weather(
    nx: int = Query(DEFAULT_NX, description="기상청 격자 X"),
    ny: int = Query(DEFAULT_NY, description="기상청 격자 Y"),
) -> WeatherResponse:
    """현재 기온·상태를 JSON으로 반환한다 (기상청 초단기실황 기반)."""
    return get_current_weather(nx, ny)


@app.post("/api/weather/logs", response_model=database.WeatherLog, status_code=201)
def create_weather_log(
    nx: int = Query(DEFAULT_NX, description="기상청 격자 X"),
    ny: int = Query(DEFAULT_NY, description="기상청 격자 Y"),
) -> database.WeatherLog:
    """현재 기상 데이터를 조회해 SQLite에 적재하고 저장된 행을 반환한다.

    샘플(mock) 데이터는 실측값이 아니므로 적재하지 않고 503을 반환한다.
    """
    weather = get_current_weather(nx, ny)
    if weather.source != "kma":
        raise HTTPException(status_code=503, detail=f"실측 데이터를 가져오지 못해 저장하지 않았습니다: {weather.note}")
    return database.insert_weather_log(weather.temperature_c, weather.status, weather.observed_at)


@app.get("/api/weather/logs", response_model=list[database.WeatherLog])
def read_weather_logs(limit: int = Query(50, ge=1, le=500, description="최대 조회 건수")) -> list[database.WeatherLog]:
    """적재된 기상 로그를 최신순으로 조회한다."""
    return database.list_weather_logs(limit)
