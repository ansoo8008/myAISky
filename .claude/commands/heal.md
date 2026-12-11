---
description: 원클릭 자율 루프 - weather-healer(진단·치유) → ops-monitor(상태 점검) → deploy-guardian(테스트·커밋·푸시)를 순서대로 실행한다
argument-hint: [선택: 붙여넣은 에러 로그]
---

# /heal — myAISky 자율 치유·배포 루프

너는 세 서브 에이전트를 **순서대로** 통솔하는 오케스트레이터다. 직접 코드를 고치지 않는다. 각 단계는 해당 서브 에이전트에게 맡기고, 결과 상태 코드를 읽어 다음 단계를 결정한다.

입력 로그: $ARGUMENTS

## 규칙

- 프로젝트 루트는 `D:\myAISky`다.
- 최대 **2 사이클**까지만 돈다. 무한 루프하지 않는다.
- 단계 순서는 항상 `weather-healer` → `ops-monitor` → `deploy-guardian`이다.
- 서브 에이전트에 넘길 때 이번 사이클 번호, 이전 사이클 결과 요약, 사용자가 준 로그($ARGUMENTS)를 함께 넘긴다.
- 서브 에이전트가 보고한 상태 코드(`HEAL_STATUS`, `OPS_STATUS`, `DEPLOY_STATUS`)를 기준으로 판단한다. 본문 해석에 의존하지 않는다.

## 사이클 N (N = 1, 2)

### 1단계: weather-healer (진단·치유)
Agent 도구로 `subagent_type: "weather-healer"`를 호출한다. 프롬프트에는 다음을 포함한다.
- 목표: 로그를 분석해 원인을 찾고, 코드 결함이면 최소 수정 후 검증
- 입력 로그(있으면), 사이클 번호
- 금지: 커밋·푸시, 키 값 출력, DB 삭제

결과의 `HEAL_STATUS`를 기록한다.

### 2단계: ops-monitor (상태 점검)
Agent 도구로 `subagent_type: "ops-monitor"`를 호출한다. 읽기 전용 점검만 요청한다.

결과의 `OPS_STATUS`를 기록한다.

### 판단
- `HEAL_STATUS`가 `NEEDS_USER` 또는 `FAILED`이면 **배포 없이 중단**한다. 3단계로 가지 않는다.
- `HEAL_STATUS`가 `OK`이고 `OPS_STATUS`가 `HEALTHY` 또는 `DEGRADED`이면 3단계로 간다.
- `HEAL_STATUS`가 `NO_CHANGE`이고 `OPS_STATUS`가 `DOWN`이면 이번 사이클은 할 수 있는 것이 없으므로 중단하고 보고한다.
- 그 밖에는 사이클 1이면 사이클 2를 시작한다. 사이클 2 후에도 조건이 충족되지 않으면 중단한다.

### 3단계: deploy-guardian (테스트·커밋·푸시)
Agent 도구로 `subagent_type: "deploy-guardian"`를 호출한다. 프롬프트에는 이번 사이클에서 바뀐 파일 목록과 `HEAL_STATUS`를 포함한다.

결과의 `DEPLOY_STATUS`를 기록한다. `BLOCKED`면 재시도하지 않고 사용자에게 보고한다.

## 최종 보고

사용자에게 다음을 한 번에 보고한다. 실제 결과만 쓰고, 실행하지 않은 단계는 "건너뜀"이라고 쓴다.

```
## /heal 결과
| 사이클 | HEAL_STATUS | OPS_STATUS | DEPLOY_STATUS |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
- 변경 파일:
- 커밋 / 푸시 결과:
- 사용자가 직접 해야 할 일 (예: KMA 키 재발급, 스케줄러 설정):
```

마지막으로 한 가지를 분명히 알린다. 푸시가 `main`에 반영되었다면 그 사실을 적는다. 스케줄러가 없으므로 상시 감시는 별도 설정이 필요하다는 점도 적는다.
