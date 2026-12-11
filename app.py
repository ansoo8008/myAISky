"""myAISky - AI Weather & Agent Monitoring Dashboard (FastAPI mini backend).

실행 (프로젝트 루트에서):
    uvicorn app:app --reload --host 0.0.0.0 --port 8000

기상청 API 인증키는 환경변수 KMA_API_KEY 로 전달합니다 (공공데이터포털 '일반 인증키(Decoding)').
키가 없으면 샌드박스 확인용 샘플 데이터를 반환합니다.
"""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent
IMAGES_DIR = BASE_DIR / "images"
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

app = FastAPI(title="myAISky", version="0.1.0")
app.mount("/images", StaticFiles(directory=IMAGES_DIR), name="images")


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
    now_kst = datetime.now(KST)
    return WeatherResponse(
        location=DEFAULT_LOCATION,
        temperature_c=_to_float(raw.get("T1H")),
        humidity_pct=_to_float(raw.get("REH")),
        wind_speed_ms=_to_float(raw.get("WSD")),
        precipitation_type=pty,
        status=PTY_LABELS.get(pty, "알 수 없음"),
        observed_at=now_kst.strftime("%Y-%m-%d %H:%M"),
        source="kma",
    )


def _to_float(value: str | None) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


HTML_PAGE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>myAISky</title>
<style>
  :root {
    --cream: #F8F5EE;
    --cream-soft: rgba(248, 245, 238, 0.92);
    --charcoal: #2B2D31;
    --charcoal-line: #3A3D43;
    --ink: #2E2A25;
    --muted: #7A7368;
    --accent: #3E7CA6;
    --ok: #3FA66B;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; min-height: 100%; }
  body {
    font-family: "Pretendard", "Malgun Gothic", "Apple SD Gothic Neo", sans-serif;
    color: var(--ink);
    background-image: url('/images/sky.jpg');
    background-size: cover;
    background-position: center;
    background-attachment: fixed;
    background-repeat: no-repeat;
    padding: 40px 20px;
  }
  .container {
    max-width: 1200px;
    margin: 0 auto;
    background: var(--cream-soft);
    border-radius: 24px;
    box-shadow: 0 18px 50px rgba(20, 30, 45, 0.28);
    padding: 32px 36px 36px;
  }

  /* 헤더 */
  header { display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap; }
  h1 { margin: 0; font-size: 34px; letter-spacing: -0.5px; }
  .subtitle { margin: 4px 0 0; color: var(--muted); font-size: 15px; }
  .badge {
    display: inline-flex; align-items: center; gap: 8px;
    background: #E6F3EA; color: #2F7A50;
    padding: 8px 14px; border-radius: 999px; font-size: 14px; font-weight: 600;
  }
  .badge .dot { width: 9px; height: 9px; border-radius: 50%; background: var(--ok); box-shadow: 0 0 0 4px rgba(63,166,107,0.25); }

  /* 상단 통계 카드 */
  .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-top: 28px; }
  .stat {
    background: #FFFFFF; border-radius: 16px; padding: 18px 20px;
    box-shadow: 0 4px 14px rgba(0,0,0,0.06);
  }
  .stat .label { font-size: 13px; color: var(--muted); }
  .stat .value { font-size: 26px; font-weight: 700; margin-top: 6px; }
  .stat .value small { font-size: 14px; font-weight: 500; color: var(--muted); margin-left: 2px; }

  /* 메인 2분할 */
  .main { display: grid; grid-template-columns: 1.35fr 1fr; gap: 20px; margin-top: 20px; }
  .card { background: #FFFFFF; border-radius: 18px; padding: 22px 24px; box-shadow: 0 4px 14px rgba(0,0,0,0.06); }
  .card h2 { margin: 0 0 4px; font-size: 18px; }
  .card .hint { margin: 0 0 14px; font-size: 13px; color: var(--muted); }
  #trend { width: 100%; height: 180px; display: block; background: #FBFAF6; border-radius: 12px; }
  .meta-row { display: flex; gap: 18px; margin-top: 14px; font-size: 14px; color: var(--muted); flex-wrap: wrap; }
  .meta-row b { color: var(--ink); }

  .agent-panel {
    background: var(--charcoal); color: #E9E6DF; border-radius: 18px; padding: 22px 24px;
    display: flex; flex-direction: column; box-shadow: 0 4px 14px rgba(0,0,0,0.18);
  }
  .agent-panel h2 { margin: 0 0 4px; font-size: 18px; color: #FFFFFF; }
  .agent-panel .hint { margin: 0 0 14px; font-size: 13px; color: #9EA3AD; }
  #log {
    flex: 1; min-height: 240px; max-height: 300px; overflow-y: auto;
    background: #1F2124; border: 1px solid var(--charcoal-line); border-radius: 12px;
    padding: 14px; font-family: Consolas, "D2Coding", monospace; font-size: 13px; line-height: 1.6;
    white-space: pre-wrap;
  }
  .log-line.ok { color: #7BD8A0; }
  .log-line.warn { color: #F2C36B; }
  .log-line.error { color: #F28B82; }
  .log-line.sync { color: #8FC4E8; }

  /* 하단 수동 제어 패널 */
  .control { margin-top: 20px; background: #FFFFFF; border-radius: 18px; padding: 22px 24px; box-shadow: 0 4px 14px rgba(0,0,0,0.06); }
  .control h2 { margin: 0 0 4px; font-size: 18px; }
  .control .hint { margin: 0 0 16px; font-size: 13px; color: var(--muted); }
  .btn-row { display: flex; gap: 12px; flex-wrap: wrap; }
  button {
    font: inherit; font-size: 15px; font-weight: 600; cursor: pointer;
    border: none; border-radius: 12px; padding: 12px 20px; color: #FFFFFF; background: var(--accent);
    transition: transform .08s ease, opacity .2s ease;
  }
  button.secondary { background: var(--charcoal); }
  button:hover { opacity: 0.9; }
  button:active { transform: translateY(1px); }
  button:disabled { opacity: 0.5; cursor: wait; }
  #report {
    margin-top: 16px; background: #FBFAF6; border-radius: 12px; padding: 14px 16px;
    font-size: 14px; line-height: 1.7; white-space: pre-wrap; color: var(--ink); min-height: 48px;
  }
  footer { text-align: center; color: var(--muted); font-size: 12px; margin-top: 22px; }

  @media (max-width: 900px) {
    .stats { grid-template-columns: repeat(2, 1fr); }
    .main { grid-template-columns: 1fr; }
    .container { padding: 22px; }
  }
</style>
</head>
<body>
<div class="container">
  <header>
    <div>
      <h1>myAISky</h1>
      <p class="subtitle">AI Weather &amp; Agent Monitoring Dashboard</p>
    </div>
    <span class="badge"><span class="dot"></span>24/7 Sandbox Active</span>
  </header>

  <section class="stats">
    <div class="stat"><div class="label">현재 기온</div><div class="value" id="stat-temp">--<small>°C</small></div></div>
    <div class="stat"><div class="label">현재 상태</div><div class="value" id="stat-status">--</div></div>
    <div class="stat"><div class="label">습도</div><div class="value" id="stat-humidity">--</div></div>
    <div class="stat"><div class="label">풍속</div><div class="value" id="stat-wind">--</div></div>
  </section>

  <section class="main">
    <div class="card">
      <h2>실시간 기상 데이터 분석 &amp; 온도 트렌드</h2>
      <p class="hint">동기화할 때마다 기온을 누적해 추세를 그립니다 (최근 24개 샘플)</p>
      <svg id="trend" viewBox="0 0 600 180" preserveAspectRatio="none" aria-label="온도 트렌드"></svg>
      <div class="meta-row">
        <span>관측 시각: <b id="observed">--</b></span>
        <span>데이터 출처: <b id="stat-source">--</b></span>
        <span>위치: <b>서울 종로구</b></span>
      </div>
    </div>

    <div class="agent-panel">
      <h2>AI 에이전트 실시간 로그</h2>
      <p class="hint">에이전트 동작 및 API 호출 기록</p>
      <div id="log"></div>
    </div>
  </section>

  <section class="control">
    <h2>Manual Control Panel</h2>
    <p class="hint">기상 데이터를 수동으로 동기화하고, 현재 데이터로 요약 리포트를 생성합니다.</p>
    <div class="btn-row">
      <button id="btn-sync" onclick="syncWeather()">데이터 동기화</button>
      <button id="btn-report" class="secondary" onclick="generateReport()">리포트 생성</button>
    </div>
    <div id="report">아직 생성된 리포트가 없습니다.</div>
  </section>

  <footer>myAISky · FastAPI backend · /api/weather</footer>
</div>

<script>
  const trend = [];
  let lastData = null;
  const logEl = document.getElementById('log');

  function log(message, level = 'INFO') {
    const time = new Date().toLocaleTimeString('ko-KR', { hour12: false });
    const line = document.createElement('div');
    line.className = 'log-line ' + level.toLowerCase();
    line.textContent = '[' + time + '] ' + level.padEnd(5) + ' ' + message;
    logEl.appendChild(line);
    logEl.scrollTop = logEl.scrollHeight;
  }

  function setText(id, value) {
    document.getElementById(id).textContent = value;
  }

  function render(d) {
    lastData = d;
    setText('stat-temp', d.temperature_c != null ? d.temperature_c.toFixed(1) : '--');
    document.getElementById('stat-temp').insertAdjacentHTML('beforeend', '<small>°C</small>');
    setText('stat-status', d.status);
    setText('stat-humidity', d.humidity_pct != null ? d.humidity_pct + '%' : '--');
    setText('stat-wind', d.wind_speed_ms != null ? d.wind_speed_ms + ' m/s' : '--');
    setText('observed', d.observed_at);
    setText('stat-source', d.source === 'kma' ? '기상청 초단기실황' : '샘플 데이터');
    if (d.temperature_c != null) {
      trend.push(d.temperature_c);
      if (trend.length > 24) trend.shift();
      drawTrend();
    }
  }

  function drawTrend() {
    const svg = document.getElementById('trend');
    if (trend.length < 2) { svg.innerHTML = ''; return; }
    const W = 600, H = 180, PAD = 20;
    const min = Math.min(...trend), max = Math.max(...trend);
    const span = (max - min) || 1;
    const points = trend.map((t, i) => {
      const x = PAD + (i / (trend.length - 1)) * (W - PAD * 2);
      const y = H - PAD - ((t - min) / span) * (H - PAD * 2);
      return x.toFixed(1) + ',' + y.toFixed(1);
    });
    svg.innerHTML =
      '<polyline fill="none" stroke="#3E7CA6" stroke-width="3" stroke-linejoin="round" points="' + points.join(' ') + '"/>' +
      '<text x="' + PAD + '" y="16" font-size="12" fill="#7A7368">max ' + max.toFixed(1) + '°C</text>' +
      '<text x="' + PAD + '" y="' + (H - 4) + '" font-size="12" fill="#7A7368">min ' + min.toFixed(1) + '°C</text>';
  }

  async function syncWeather() {
    const btn = document.getElementById('btn-sync');
    btn.disabled = true;
    log('기상 데이터 동기화 요청 (/api/weather)', 'SYNC');
    try {
      const res = await fetch('/api/weather');
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const d = await res.json();
      render(d);
      const temp = d.temperature_c != null ? d.temperature_c.toFixed(1) + '°C' : '온도 없음';
      log('수신 완료: ' + temp + ' · ' + d.status + ' (' + d.source + ')', 'OK');
      if (d.note) log('참고: ' + d.note, 'WARN');
    } catch (err) {
      log('동기화 실패: ' + err.message, 'ERROR');
    } finally {
      btn.disabled = false;
    }
  }

  function generateReport() {
    if (!lastData) {
      log('리포트를 만들려면 먼저 데이터 동기화를 실행하세요.', 'WARN');
      return;
    }
    const d = lastData;
    const tempText = d.temperature_c != null ? d.temperature_c.toFixed(1) + '°C' : '측정값 없음';
    const trendText = trend.length >= 2
      ? '최근 ' + trend.length + '회 기온 범위 ' + Math.min(...trend).toFixed(1) + '~' + Math.max(...trend).toFixed(1) + '°C'
      : '추세 데이터 부족 (동기화 2회 이상 필요)';
    setText('report',
      '[myAISky 기상 리포트]\\n' +
      '· 위치: ' + d.location + '\\n' +
      '· 관측 시각: ' + d.observed_at + '\\n' +
      '· 현재 기온: ' + tempText + ' / 상태: ' + d.status + '\\n' +
      '· 습도: ' + (d.humidity_pct ?? '--') + '% / 풍속: ' + (d.wind_speed_ms ?? '--') + ' m/s\\n' +
      '· ' + trendText + '\\n' +
      '· 데이터 출처: ' + (d.source === 'kma' ? '기상청 초단기실황' : '샘플 데이터'));
    log('리포트 생성 완료', 'OK');
  }

  // 초기 로딩 로그 및 1회 자동 동기화
  log('myAISky 대시보드 초기화 완료', 'INFO');
  log('AI 에이전트 대기 중 (sandbox)', 'INFO');
  syncWeather();
</script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def dashboard() -> str:
    """myAISky 대시보드 HTML을 반환한다."""
    return HTML_PAGE


@app.get("/api/weather", response_model=WeatherResponse)
def api_weather(
    nx: int = Query(DEFAULT_NX, description="기상청 격자 X"),
    ny: int = Query(DEFAULT_NY, description="기상청 격자 Y"),
) -> WeatherResponse:
    """현재 기온·상태를 JSON으로 반환한다 (기상청 초단기실황 기반)."""
    return get_current_weather(nx, ny)
