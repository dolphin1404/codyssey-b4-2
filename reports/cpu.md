# [Bug] CPU — Watchdog 보호 종료 분석

상태: 실제 바이너리 관측 전. 재현·증거 수집 계획.

## 1. Description (현상 설명)

`cpu-before`와 `cpu-after`는 CPU_MAX_OCCUPY만 10에서 100으로 변경한다.
MEMORY_LIMIT=512, MULTI_THREAD_ENABLE=false, 컨테이너 CPU 상한 1개는 동일하다.

## 2. Evidence & Logs (증거 자료)

관제 CPU/RSS와 `ps -L` 출력, WATCHDOG/SIGTERM 로그, 실제 종료 코드를
두 실행에서 수집한다. 현재 실제 증거는 없다.
`ps %CPU`는 수명 동안의 평균이므로 순간 사용률과 같다고 해석하지 않는다.
급상승 구간이 보이면 별도 `top -b -H -p PID` 표본도 확보한다.

## 3. Root Cause Analysis (원인 분석)

시스템 전체의 부하와 대상 프로세스의 사용률을 구분한다.
Watchdog 메시지가 있어야 정책에 따른 종료라는 결론을 내릴 수 있다.
MEMORY_LIMIT를 높여도 먼저 메모리 보호가 발동하면 CPU 원인으로 보고하지 않는다.
격리 CPU 제한은 두 실험에 동일하게 적용하지만 측정치에 영향을 줄 수 있다.

## 4. Workaround & Verification (조치 및 검증)

| 항목 | Before | After |
| --- | --- | --- |
| CPU_MAX_OCCUPY | 10% | 100% |
| 관제 CPU 최대값 | 미측정 | 미측정 |
| 생존 시간/종료 여부 | 미측정 | 미측정 |
| Watchdog 로그 | 미수집 | 미수집 |

상향은 임시 조치다. 부하의 원인을 고친 것으로 해석하지 않는다.
