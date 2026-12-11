"""기상청 단기예보 서비스(VilageFcstInfoService_2.0) 클라이언트 및 현재 기상 데이터 모델.

- 초단기실황(getUltraSrtNcst): 현재 기온(T1H), 습도(REH), 풍속(WSD), 강수형태(PTY)
- 초단기예보(getUltraSrtFcst): 하늘상태(SKY). 강수가 없을 때 맑음/구름많음/흐림 판단에 사용
"""

import logging
import os
from datetime import datetime, timedelta, timezone

import requests
from pydantic import BaseModel

logger = logging.getLogger("myAISky.kma")

KST = timezone(timedelta(hours=9))

KMA_BASE_URL = "https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0"
KMA_SERVICE_KEY = os.getenv("KMA_SERVICE_KEY", "")

# 서울 격자 좌표
DEFAULT_NX, DEFAULT_NY = 55, 127
DEFAULT_LOCATION = "서울"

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

# 초단기예보 하늘상태(SKY) 코드
SKY_LABELS = {
    1: "맑음",
    3: "구름많음",
    4: "흐림",
}


class WeatherResponse(BaseModel):
    location: str
    temperature_c: float | None
    humidity_pct: float | None
    wind_speed_ms: float | None
    precipitation_type: int
    status: str  # 날씨 상태: 강수 있으면 강수형태, 없으면 하늘상태
    observed_at: str  # 관측 기준 시각 "YYYY-MM-DD HH:00"
    source: str  # "kma" (기상청 실황) | "mock" (샘플)
    note: str | None = None
    saved_log_id: int | None = None  # SQLite weather_logs 행 id (저장된 경우)


def _nowcast_base(now: datetime) -> datetime:
    """초단기실황은 매시 40분에 발표되므로, 40분 이전이면 직전 정시를 기준으로 한다."""
    return now.replace(second=0, microsecond=0) if now.minute >= 40 else (now - timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)


def _ultra_forecast_base(now: datetime) -> datetime:
    """초단기예보는 매시 45분에 발표되며 base_time은 HH30이다."""
    base = now if now.minute >= 45 else now - timedelta(hours=1)
    return base.replace(minute=30, second=0, microsecond=0)


def _call_kma(endpoint: str, params: dict, timeout: float = 5.0) -> list[dict]:
    """KMA 엔드포인트를 호출하고 응답 items 목록을 반환한다."""
    if not KMA_SERVICE_KEY:
        raise RuntimeError("KMA_SERVICE_KEY 환경변수가 설정되지 않았습니다.")

    query = {"serviceKey": KMA_SERVICE_KEY, "pageNo": 1, "numOfRows": 300, "dataType": "JSON", **params}
    try:
        resp = requests.get(f"{KMA_BASE_URL}/{endpoint}", params=query, timeout=timeout)
        resp.raise_for_status()

        body = resp.json()["response"]
        header = body["header"]
        if header["resultCode"] != "00":
            raise RuntimeError(f"KMA API 오류 {header['resultCode']}: {header['resultMsg']}")
        items = body["body"]["items"]["item"]
    except Exception as exc:
        logger.error("KMA API 연결 실패 [%s] base=%s/%s: %s", endpoint, params.get("base_date"), params.get("base_time"), exc)
        raise

    logger.info("KMA API 연결 성공 [%s] base=%s/%s items=%d", endpoint, params.get("base_date"), params.get("base_time"), len(items))
    return items


def fetch_kma_nowcast(nx: int = DEFAULT_NX, ny: int = DEFAULT_NY) -> tuple[dict, datetime]:
    """초단기실황 조회. ({카테고리: 관측값}, 관측 기준시각)을 반환한다."""
    base = _nowcast_base(datetime.now(KST))
    items = _call_kma(
        "getUltraSrtNcst",
        {
            "base_date": base.strftime("%Y%m%d"),
            "base_time": base.strftime("%H00"),
            "nx": nx,
            "ny": ny,
        },
    )
    return {item["category"]: item["obsrValue"] for item in items}, base


def fetch_kma_sky(nx: int = DEFAULT_NX, ny: int = DEFAULT_NY) -> int | None:
    """초단기예보에서 가장 가까운 시각의 하늘상태(SKY) 코드를 반환한다. 없으면 None."""
    base = _ultra_forecast_base(datetime.now(KST))
    items = _call_kma(
        "getUltraSrtFcst",
        {
            "base_date": base.strftime("%Y%m%d"),
            "base_time": base.strftime("%H%M"),
            "nx": nx,
            "ny": ny,
        },
    )
    # 응답은 예보 시각 오름차순이므로 첫 SKY 항목이 가장 가까운 예보다.
    for item in items:
        if item["category"] == "SKY":
            return int(float(item["fcstValue"]))
    return None


def _to_float(value: str | None) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _condition_label(pty: int, sky: int | None) -> str:
    if pty != 0:
        return PTY_LABELS.get(pty, "알 수 없음")
    return SKY_LABELS.get(sky, PTY_LABELS[0])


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
    """현재 기온과 날씨 상태를 기상청 API에서 조회한다. 실패 시 샘플 데이터로 폴백한다."""
    try:
        raw, base = fetch_kma_nowcast(nx, ny)
    except Exception as exc:  # 키 미설정, 네트워크 오류, 응답 형식 오류 모두 폴백
        logger.warning("기상청 실측 조회 실패, 샘플 데이터로 대체: %s", exc)
        return _mock_weather(note=str(exc))

    pty = int(float(raw.get("PTY", 0)))

    # 하늘상태 조회 실패는 치명적이지 않으므로 강수형태 기준 라벨로 대신한다.
    try:
        sky = fetch_kma_sky(nx, ny) if pty == 0 else None
    except Exception as exc:
        logger.warning("하늘상태(SKY) 조회 실패, 강수형태 기준 라벨로 대체: %s", exc)
        sky = None

    return WeatherResponse(
        location=DEFAULT_LOCATION,
        temperature_c=_to_float(raw.get("T1H")),
        humidity_pct=_to_float(raw.get("REH")),
        wind_speed_ms=_to_float(raw.get("WSD")),
        precipitation_type=pty,
        status=_condition_label(pty, sky),
        observed_at=base.strftime("%Y-%m-%d %H:00"),
        source="kma",
    )
