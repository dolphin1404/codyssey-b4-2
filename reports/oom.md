# [Bug] OOM — 메모리 보호 정책에 따른 종료 분석

상태: 제공 바이너리 다운로드가 완료되지 않아 실제 관측 전이다.
아래는 실행 계획이며, 아직 발생 사실 또는 완료된 리포트가 아니다.

## 1. Description (현상 설명)

`oom-before`(MEMORY_LIMIT=50)와 `oom-after`(100)를 같은 조건에서 실행한다.
다른 설정은 CPU_MAX_OCCUPY=100, MULTI_THREAD_ENABLE=false로 유지한다.
실제 종료 조건과 생존 시간을 수집한 뒤 이 구간을 관측 사실로 바꾼다.

## 2. Evidence & Logs (증거 자료)

- `monitor.csv`: 시간에 따른 RSS KiB 상승 수치
- `stdout.log`, `stderr.log`, `runtime/logs/`: MemoryGuard, Memory limit exceeded,
  SELF-TERMINATED 로그가 실제 출력되는지 확인
- `settings.json`: 두 실행의 임계치, 관측 시간, exit code 및 Docker OOMKilled

실제 로그: 미수집. 예제 수치를 증거로 넣지 않는다.

## 3. Root Cause Analysis (원인 분석)

RSS 상승과 보호 로그가 함께 확인되면 지속적인 메모리 보유로 임계치를 넘었다는
가설을 세울 수 있다. 소스를 보지 않으므로 정확한 누수 지점은 확정할 수 없다.
애플리케이션의 MemoryGuard 종료와 커널/cgroup OOM kill은 구분한다.
`OOMKilled=true`이면 실험 격리 한도가 개입했을 가능성을 별도로 분석한다.

## 4. Workaround & Verification (조치 및 검증)

| 비교 항목 | Before | After |
| --- | --- | --- |
| MEMORY_LIMIT | 50 MB | 100 MB |
| 실제 생존 시간 | 미측정 | 미측정 |
| 시작/최종 RSS | 미측정 | 미측정 |
| 종료 원인 | 미확인 | 미확인 |

한도를 올려 생존 시간이 늘더라도 누수의 근본 해결이라고 결론내리지 않는다.
실험 시간이 먼저 끝났으면 생존 시간을 하한으로 기록한다.
