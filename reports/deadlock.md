# [Bug] Deadlock — 스레드 간 자원 대기로 인한 무응답 분석

상태: 실제 바이너리 관측 전. 재현·증거 수집 계획.

## 1. Description (현상 설명)

`deadlock-before`(MULTI_THREAD_ENABLE=true), `deadlock-after`(false)를 비교한다.
MEMORY_LIMIT=512, CPU_MAX_OCCUPY=100은 동일하게 유지한다.

## 2. Evidence & Logs (증거 자료)

- `threads.log`: PID/TID, CPU, RSS, STAT, WCHAN의 시간별 관측
- 마지막 WAITING/BLOCKED 로그 및 마지막 로그 이후 경과 시간
- `settings.json`: 관측 종료 직전 프로세스 Running 여부

현재 실제 증거는 없다. 정상 idle도 낮은 CPU와 변하지 않는 로그를 보일 수 있으므로
PID 생존과 로그 정체만으로 교착을 확정하지 않는다.

## 3. Root Cause Analysis (원인 분석)

실제 로그에서 A가 락1을 보유하며 락2를 기다리고 B가 락2를 보유하며 락1을 기다리는지
확인한다. 상호 배제, 점유 대기, 비선점, 순환 대기 조건을 관측 내용에 연결한다.
`futex` 대기는 락 대기 가능성을 뒷받침하지만 단독으로 순환 대기를 증명하지 않는다.

## 4. Workaround & Verification (조치 및 검증)

| 항목 | Before (true) | After (false) |
| --- | --- | --- |
| PID 존재 | 미측정 | 미측정 |
| CPU/RSS 변화 | 미측정 | 미측정 |
| 마지막 작업 로그 | 미수집 | 미수집 |
| 동일 관측 시간에서 진행 여부 | 미확인 | 미확인 |

실험 종료를 위해 보낸 stop/SIGTERM은 장애에 의한 자연 종료와 구분한다.
싱글 스레드에서 진행이 확인되어야 회피 효과를 기록할 수 있다.
