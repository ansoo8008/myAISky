"""SQLite 적재 허브: backend/weather_logs.db 를 자동 생성하고 기상 로그를 저장·조회한다.

모든 SQL은 파라미터 바인딩(?)을 사용한다.
"""

import sqlite3
from contextlib import closing
from pathlib import Path

from pydantic import BaseModel

DB_PATH = Path(__file__).resolve().parent / "weather_logs.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS weather_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    temperature REAL,
    condition   TEXT NOT NULL,
    timestamp   TEXT NOT NULL
);
-- 관측 시각 단위로 한 건만 저장 (같은 시각 재조회 시 중복 INSERT 방지)
CREATE UNIQUE INDEX IF NOT EXISTS ux_weather_logs_timestamp ON weather_logs(timestamp);
"""


class WeatherLog(BaseModel):
    id: int
    temperature: float | None
    condition: str
    timestamp: str


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """DB 파일, weather_logs 테이블, 중복 방지 인덱스가 없으면 생성한다."""
    with closing(_connect()) as conn, conn:
        conn.executescript(SCHEMA)


def save_weather_reading(temperature: float | None, condition: str, timestamp: str) -> WeatherLog:
    """관측 시각(timestamp) 기준으로 한 건을 저장하고, 저장된(또는 기존) 행을 반환한다."""
    with closing(_connect()) as conn, conn:
        conn.execute(
            "INSERT OR IGNORE INTO weather_logs (temperature, condition, timestamp) VALUES (?, ?, ?)",
            (temperature, condition, timestamp),
        )
        row = conn.execute(
            "SELECT * FROM weather_logs WHERE timestamp = ?", (timestamp,)
        ).fetchone()
    return WeatherLog(**dict(row))


def list_weather_logs(limit: int = 50) -> list[WeatherLog]:
    """최신 로그부터 limit 개 반환한다."""
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT * FROM weather_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [WeatherLog(**dict(row)) for row in rows]
