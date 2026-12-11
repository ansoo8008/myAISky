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
)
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
    """DB 파일과 weather_logs 테이블이 없으면 생성한다."""
    with closing(_connect()) as conn, conn:
        conn.execute(SCHEMA)


def insert_weather_log(temperature: float | None, condition: str, timestamp: str) -> WeatherLog:
    with closing(_connect()) as conn, conn:
        cur = conn.execute(
            "INSERT INTO weather_logs (temperature, condition, timestamp) VALUES (?, ?, ?)",
            (temperature, condition, timestamp),
        )
        row = conn.execute("SELECT * FROM weather_logs WHERE id = ?", (cur.lastrowid,)).fetchone()
    return WeatherLog(**dict(row))


def list_weather_logs(limit: int = 50) -> list[WeatherLog]:
    """최신 로그부터 limit 개 반환한다."""
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT * FROM weather_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [WeatherLog(**dict(row)) for row in rows]
