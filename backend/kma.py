"""기상청 초단기실황 API 클라이언트 및 현재 기상 데이터 모델."""

import os
from datetime import datetime, timedelta, timezone

import requests
from pydantic import BaseModel

KST = timezone(timedelta(hours=9))

# 기상청 단기예보 서비스 - 초단기실황 조회
KMA_NOWCAST_URL = (
    "http://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getUltraSrtNcst"
)
KMA_API_KEY = os.getenv("KMA_API_KEY", "")

# 기본 격자 좌표 (서울 종로구)
DEFAULT_NX, DEFAULT_NY = 60, 127
DEFAULT_LOCATION = "서울 종로구"

# 초단기실황 강수형태(PTY) 코드
PTY_LABELS = {
    0: "강수 없음",
    1: "비",
    2: "비/눈",
    3: "눈",
    5: "빗방울",
    6: "빗방울/눈날림",
    7: "눈날림",
}


class WeatherResponse(BaseModel):
    location: str
    temperature_c: float | None
    humidity_pct: float | None
    wind_speed_ms: float | None
    precipitation_type: int
    status: str
    observed_at: str
    source: str  # "kma" (기상청 실황) | "mock" (샘플)
    note: str | None = None


def _nowcast_base_time(now: datetime) -> tuple[str, str]:
    """초단기실황은 매시 40분에 발표되므로, 40분 이전이면 직전 정시를 사용한다."""
    base = now if now.minute >= 40 else now - timedelta(hours=1)
    return base.strftime("%Y%m%d"), base.strftime("%H00")


def fetch_kma_nowcast(nx: int = DEFAULT_NX, ny: int = DEFAULT_NY, timeout: float = 5.0) -> dict:
    """기상청 초단기실황 API를 호출해 {카테고리: 관측값} 딕셔너리를 반환한다.

    주요 카테고리: T1H(기온 ℃), REH(습도 %), WSD(풍속 m/s), PTY(강수형태 코드), RN1(1시간 강수량 mm)
    """
    if not KMA_API_KEY:
        raise RuntimeError("KMA_API_KEY 환경변수가 설정되지 않았습니다.")

    base_date, base_time = _nowcast_base_time(datetime.now(KST))
    params = {
        "serviceKey": KMA_API_KEY,
        "pageNo": 1,
        "numOfRows": 10,
        "dataType": "JSON",
        "base_date": base_date,
        "base_time": base_time,
        "nx": nx,
        "ny": ny,
    }
    resp = requests.get(KMA_NOWCAST_URL, params=params, timeout=timeout)
    resp.raise_for_status()

    body = resp.json()["response"]
    header = body["header"]
    if header["resultCode"] != "00":
        raise RuntimeError(f"KMA API 오류 {header['resultCode']}: {header['resultMsg']}")

    items = body["body"]["items"]["item"]
    return {item["category"]: item["obsrValue"] for item in items}


def _to_float(value: str | None) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _mock_weather(note: str) -> WeatherResponse:
    return WeatherResponse(
        location=DEFAULT_LOCATION,
        temperature_c=21.4,
        humidity_pct=48.0,
        wind_speed_ms=2.1,
        precipitation_type=0,
        status=PTY_LABELS[0],
        observed_at=datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
        source="mock",
        note=note,
    )


def get_current_weather(nx: int = DEFAULT_NX, ny: int = DEFAULT_NY) -> WeatherResponse:
    """현재 기온과 상태를 조회한다. 실패 시 샘플 데이터로 폴백한다."""
    try:
        raw = fetch_kma_nowcast(nx, ny)
    except Exception as exc:  # 키 미설정, 네트워크 오류, 응답 형식 오류 모두 폴백
        return _mock_weather(note=str(exc))

    pty = int(float(raw.get("PTY", 0)))
    return WeatherResponse(
        location=DEFAULT_LOCATION,
        temperature_c=_to_float(raw.get("T1H")),
        humidity_pct=_to_float(raw.get("REH")),
        wind_speed_ms=_to_float(raw.get("WSD")),
        precipitation_type=pty,
        status=PTY_LABELS.get(pty, "알 수 없음"),
        observed_at=datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
        source="kma",
    )
