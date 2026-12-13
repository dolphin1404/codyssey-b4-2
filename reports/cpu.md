# [Bug] CPU · Watchdog 보호 종료 분석

## 1. 현상

동일한 제공 바이너리의 `CPU_MAX_OCCUPY`를 `90`에서 `50`으로 바꿨다. `MEMORY_LIMIT=512`, `MULTI_THREAD_ENABLE=false`, 컨테이너 CPU 상한 1개와 샘플링 주기는 유지했다. 90 설정에서는 앱 내부 부하가 `50.94%`에 이르자 `CPU Threshold Violated!`를 남기고 종료됐다. 50 설정에서는 앱이 `50.00%`에서 쿨다운에 진입했고 관측 한도까지 생존했다.

## 2. 증거

- Before [설정·종료 상태](../evidence/submitted/cpu-before/settings.json) · [CPU CSV](../evidence/submitted/cpu-before/monitor.csv) · [top](../evidence/submitted/cpu-before/top.log) · [앱 로그](../evidence/submitted/cpu-before/stdout.log) · [표준 오류](../evidence/submitted/cpu-before/stderr.log)
- After [설정·종료 상태](../evidence/submitted/cpu-after/settings.json) · [CPU CSV](../evidence/submitted/cpu-after/monitor.csv) · [top](../evidence/submitted/cpu-after/top.log) · [앱 로그](../evidence/submitted/cpu-after/stdout.log) · [표준 오류](../evidence/submitted/cpu-after/stderr.log)

```text
2026-12-13T07:00:08.001751080Z 2026-12-13 07:00:08,000 [INFO] [CpuWorker] Started. Maximum CPU Limit: 90%
2026-12-13T07:00:36.127025814Z 2026-12-13 07:00:36,119 [INFO] [CpuWorker] Current Load: 44.86%
2026-12-13T07:00:39.262541367Z 2026-12-13 07:00:39,236 [INFO] [CpuWorker] Current Load: 50.94%
2026-12-13T07:00:39.406660589Z 2026-12-13 07:00:39,389 [CRITICAL] [CpuWorker] CPU Threshold Violated! (50.94%).
2026-12-13T07:01:23.886056737Z 2026-12-13 07:01:23,885 [INFO] [CpuWorker] Peak reached (50.00%). Starting cooldown...
2026-12-13T07:01:49.039078939Z 2026-12-13 07:01:49,038 [INFO] [CpuWorker] Cooldown complete (5.00%). Resuming load increase...
```

90 설정에서 호스트 워커 PID `2486`의 `top` CPU는 `07:00:38`에 `0.0%`였고 `07:00:39`에는 대상 행이 사라졌다. `monitor.csv`의 마지막 표본인 `07:00:38.920Z`에서 `ps` 수명 평균은 `2.9%`, 구간 CPU는 `0.00%`였다. 뒤이어 `07:00:39.406Z`의 앱 보호 오류와 `07:00:39.431Z`의 컨테이너 종료가 기록됐다. OS 자료는 종료 직전 CPU 과점유를 입증하지 않는다. 해당 자연 종료의 표준 출력·표준 오류에는 `WATCHDOG` 또는 `SIGTERM`이라는 문자열이 없다.

신호를 확인하는 별도 90 설정 실행에서는 `2026-12-13 07:03:13.613 UTC`에 앱이 내부 부하 `54.379999999999995%`에서 `CPU Threshold Violated!`를 기록했다. 워커 PID `10`의 `strace`에서 시각 `1797145393.614646`에 `kill(10, SIGTERM) = 0`이 호출됐고 `si_pid=10`인 `SIGTERM` 수신과 신호 종료가 이어졌다. 비교 실행의 코드 `1`은 각 컨테이너 런처 종료 코드다. [별도 실행 앱 로그](../evidence/submitted/cpu-signal/stdout.log) · [신호 시스템 호출](../evidence/submitted/cpu-signal/strace.log)

1. `settings.json`과 `monitor.csv`에서 비교 설정, 작업 프로세스의 호스트 PID, 수명 평균 CPU(`cpu_percent`), 관측 구간 CPU(`cpu_interval_percent`)와 시각을 확인한다.
2. 같은 PID를 대상으로 `top` 표본을 얻는다. `-b`는 저장 가능한 배치 형식, `-d 1`은 1초 간격, `-n 5`는 5회, `-p`는 대상 PID, `-H`는 스레드별 표시다. 간격별 비교에는 두 번째 화면부터 사용한다.
3. 앱 로그에서 실제 `WATCHDOG` 및 `SIGTERM` 메시지 유무를 확인한다. OS의 CPU 관측 시각, Watchdog의 임계치 메시지, 실행 종료 상태를 같은 시간축에 놓는다.
4. `observation_end=process_exit`는 관측 중 자연 종료다. `time_limit` 뒤 수집기가 보낸 stop 신호는 실험 정리에 따른 종료로 기록한다.

```bash
ps -p "$PID" -o pid,pcpu,stat,etimes,comm
top -b -d 1 -n 5 -p "$PID"
top -b -d 1 -n 5 -H -p "$PID"
rg -ni 'watchdog|sigterm|memoryguard|memory limit exceeded' "$RUN"
```

`ps`의 `%CPU`는 프로세스 수명 동안 CPU를 사용한 시간의 평균이다. `cpu_interval_percent`는 두 표본 사이 `/proc/<PID>/stat`의 사용자·커널 CPU 시간 증가분을 같은 구간의 실제 경과 시간으로 나눈 값이다. `top`에서도 갱신 구간의 사용률을 확인할 수 있다. Watchdog 로그가 출력한 CPU 값과 설정은 별도로 기록한다. `PID`에는 실행 중인 호스트 PID를, `RUN`에는 해당 실험 경로를 넣는다.

## 3. 원인

CPU 과점유가 지속되면 같은 서버의 다른 프로세스가 CPU 시간을 얻기 어려워져 요청 지연과 타임아웃이 늘 수 있다. 애플리케이션 Watchdog은 해당 프로세스의 실행을 중단해 과점유가 주변 서비스에 미치는 영향을 줄이도록 설계된 보호 수단이다.

실측에서는 앱의 `Current Load` 상승, `CPU Threshold Violated!`, 자연 종료가 순서대로 나타났다. 90 설정의 기동 로그에는 `Recommend Under 50%`가 출력됐다. 별도 신호 추적에서 워커의 자체 `SIGTERM` 호출을 확인했다. 종료 직전 Linux 구간 CPU 표본에서 같은 임계치 초과는 관측되지 않았다.

## 4. 조치 및 Before & After

| 비교 항목 | Before | After |
| --- | --- | --- |
| `CPU_MAX_OCCUPY` | 90 | 50 |
| 호스트 워커 PID / 컨테이너 워커 PID | `2486` / `7` | `4564` / `6` |
| 컨테이너 시작 → 관측 종료 시점, UTC | `07:00:02.994` → `07:00:39.431` 자연 종료 | `07:00:49.240` → `07:01:49.766` 관측 한도 |
| OS 수명 평균 CPU 최대 / 구간 CPU 최대 | `68.7%` / `41.13%` | `17.6%` / `26.21%` |
| 앱 부하 최대·동작 | `50.94%`, 보호 오류 | `50.00%`, 쿨다운 후 `5.00%` |
| 생존 시간·자연 종료 여부 | `36.436초`, `process_exit`, 코드 `1` | `60.527초` 이상, `time_limit`, 정리 전 실행 중 |

50 설정에서는 관측 한도에서 수집기가 `docker stop`을 요청했다. 정리 이후의 최종 코드 `1`과 Before에 기록된 자연 종료 코드 `1`은 각각의 `runner_requested_stop`과 `observation_end`로 구분한다. OS CPU 최댓값에는 앱 초기화 구간이 포함되어 있다. 50 설정에서도 RSS가 증가했으므로 안정화 여부는 이번 관측 구간에 한정한다.
