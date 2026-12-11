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

const STATUS_ICONS = { '맑음': '☀️', '구름많음': '⛅', '흐림': '☁️', '강수 없음': '🌤️', '비': '🌧️', '빗방울': '🌦️', '비/눈': '🌨️', '눈': '❄️', '눈날림': '🌨️', '빗방울/눈날림': '🌨️' };
const AUTO_REFRESH_MS = 5 * 60 * 1000;

function statusIcon(status) {
  return STATUS_ICONS[status] || '🌡️';
}

function render(d) {
  lastData = d;
  setText('stat-temp', d.temperature_c != null ? d.temperature_c.toFixed(1) : '--');
  document.getElementById('stat-temp').insertAdjacentHTML('beforeend', '<small>°C</small>');
  setText('stat-status', statusIcon(d.status) + ' ' + d.status);
  setText('stat-humidity', d.humidity_pct != null ? d.humidity_pct + '%' : '--');
  setText('stat-wind', d.wind_speed_ms != null ? d.wind_speed_ms + ' m/s' : '--');
  setText('observed', d.observed_at);
  setText('stat-source', d.source === 'kma' ? 'Korea Meteorological Administration (KMA)' : '샘플 데이터');
  setText('log-id', d.saved_log_id != null ? '#' + d.saved_log_id : '미저장');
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
    if (!res.ok) {
      // FastAPI 오류 응답의 detail이 있으면 함께 표시한다 (없으면 본문 무시)
      let detail = '';
      try { detail = (await res.json()).detail || ''; } catch (_) { /* 본문이 JSON이 아님 */ }
      throw new Error('HTTP ' + res.status + (detail ? ' - ' + detail : ''));
    }
    const d = await res.json();
    render(d);
    if (d.source === 'kma') {
      const temp = d.temperature_c != null ? d.temperature_c.toFixed(1) + '°C' : '온도 없음';
      const saved = d.saved_log_id != null ? ' · DB #' + d.saved_log_id : '';
      log('동기화 성공: ' + temp + ' · ' + d.status + ' · Korea Meteorological Administration (KMA)' + saved, 'OK');
      if (d.note) log('참고: ' + d.note, 'WARN');
    } else {
      // 백엔드는 기상청 실패 시 샘플(mock)을 200으로 돌려주므로 여기서 실패로 판정한다.
      log('동기화 실패: 기상청 실측값을 가져오지 못해 샘플 데이터를 표시합니다', 'ERROR');
      log('오류 메시지: ' + (d.note || '원인 미상'), 'ERROR');
    }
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
    '[myAISky 기상 리포트]\n' +
    '· 위치: ' + d.location + '\n' +
    '· 관측 시각: ' + d.observed_at + '\n' +
    '· 현재 기온: ' + tempText + ' / 상태: ' + d.status + '\n' +
    '· 습도: ' + (d.humidity_pct ?? '--') + '% / 풍속: ' + (d.wind_speed_ms ?? '--') + ' m/s\n' +
    '· ' + trendText + '\n' +
    '· 데이터 출처: ' + (d.source === 'kma' ? 'Korea Meteorological Administration (KMA)' : '샘플 데이터'));
  log('리포트 생성 완료', 'OK');
}

// 초기 로딩 로그, 1회 동기화, 이후 5분 간격 자동 갱신
log('myAISky 대시보드 초기화 완료', 'INFO');
log('AI 에이전트 대기 중 (sandbox)', 'INFO');
syncWeather();
setInterval(() => {
  log('자동 갱신 (5분 주기)', 'SYNC');
  syncWeather();
}, AUTO_REFRESH_MS);
