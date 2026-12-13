# [Bug] OOM · 메모리 증가와 보호 종료 분석

## 1. 현상

`MEMORY_LIMIT=128`과 `256`에서 동일한 제공 바이너리와 작업을 실행해 RSS 증가와 종료 시점을 비교했다. `CPU_MAX_OCCUPY=50`, `MULTI_THREAD_ENABLE=false`, 자원 한도와 샘플링 주기는 동일하게 맞췄다. 두 조건 모두 앱의 메모리 보호 정책으로 종료됐고 256 설정에서 생존 시간이 `13.783초` 늘었다.

## 2. 증거

- Before [설정·종료 상태](../evidence/submitted/oom-before/settings.json) · [RSS CSV](../evidence/submitted/oom-before/monitor.csv) · [앱 로그](../evidence/submitted/oom-before/stdout.log) · [표준 오류](../evidence/submitted/oom-before/stderr.log)
- After [설정·종료 상태](../evidence/submitted/oom-after/settings.json) · [RSS CSV](../evidence/submitted/oom-after/monitor.csv) · [앱 로그](../evidence/submitted/oom-after/stdout.log) · [표준 오류](../evidence/submitted/oom-after/stderr.log)

128 설정에서 2026-12-13 UTC 기준 호스트 워커 PID `2505`의 RSS를 추적했다. CSV는 배치마다 `25,604 KiB`씩 오르는 계단형 상승을 보였다. 앱 로그에서도 약 3초마다 힙이 `25 MB`씩 증가했다.

| 설정 | UTC | 호스트 워커 PID | RSS KiB |
| --- | --- | ---: | ---: |
| 128 | `07:00:09.204` | 2505 | 43,748 |
| 128 | `07:00:11.301` | 2505 | 69,352 |
| 128 | `07:00:14.579` | 2505 | 94,956 |
| 128 | `07:00:17.656` | 2505 | 120,560 |
| 128 | `07:00:20.700` | 2505 | 146,164 |
| 256 | `07:00:31.330` | 3643 | 43,732 |
| 256 | `07:00:47.778` | 3643 | 171,752 |
| 256 | `07:00:53.021` | 3643 | 222,960 |
| 256 | `07:00:59.368` | 3643 | 274,168 |
| 256 | `07:01:01.685` | 3643 | 274,168 |

```text
2026-12-13T07:00:23.557792438Z 2026-12-13 07:00:23,555 [CRITICAL] [MemoryGuard] Memory limit exceeded (150MB >= 128MB) / (Recommend Over 256MB)
2026-12-13T07:00:23.557801762Z 2026-12-13 07:00:23,555 [CRITICAL] [MemoryGuard] Self-terminating process 7 to prevent system instability.
2026-12-13T07:01:01.757298239Z 2026-12-13 07:01:01,756 [CRITICAL] [MemoryGuard] Memory limit exceeded (275MB >= 256MB) / (Recommend Over 256MB)
2026-12-13T07:01:01.757305549Z 2026-12-13 07:01:01,756 [CRITICAL] [MemoryGuard] Self-terminating process 8 to prevent system instability.
```

이 발췌에서 로그의 PID `7`과 `8`은 각각의 컨테이너 내부 워커 PID이며 `settings.json`의 `worker_pid_container`와 일치한다. 호스트 RSS와 앱이 직접 집계한 힙 수치는 서로 다른 측정값이다. 위 표의 첫 시점부터 최대 RSS에 처음 도달한 시점까지의 순증가율은 128 설정에서 약 `8,910 KiB/s`, 256 설정에서 약 `8,219 KiB/s`다.

신호를 확인하는 별도 128 설정 실행에서는 `2026-12-13 07:02:51.971 UTC`에 `MemoryGuard`가 내부 워커 PID `11`의 종료를 기록했다. 같은 워커의 `strace`에 시각 `1797145371.973536`의 `kill(11, SIGKILL)` 호출과 `killed by SIGKILL`이 남아 앱의 자체 종료를 확인했다. 비교 실험의 코드 `1`은 각 컨테이너 런처 종료 코드다. [별도 실행 앱 로그](../evidence/submitted/oom-signal/stdout.log) · [신호 시스템 호출](../evidence/submitted/oom-signal/strace.log)

1. `settings.json`에서 비교 설정, 바이너리 SHA-256, 관측 한도를 확인한다. `monitor.csv`의 호스트 PID와 시작 시각을 기록한다.
2. 같은 PID에서 일정 간격의 `timestamp`, `rss_kib`를 여러 시점에 뽑는다. RSS 차이를 경과 시간으로 나눠 KiB/s 증가율을 구하고 중간 값도 확인한다. 구간별 증가율이 다르면 관측한 추세대로 기록한다.
3. 앱 로그에서 `MemoryGuard`, `Memory limit exceeded`, `SELF-TERMINATED`가 실제로 출력됐는지 확인한다. 종료 직전 RSS, 보호 로그 시각, 종료 상태를 UTC 시간순으로 묶는다.
4. `settings.json`에서 `ExitCode`, Docker 사용 시 `OOMKilled`, `observation_end`를 확인한다. `process_exit`는 관측 중 자연 종료, `time_limit`는 관측 제한까지 생존했음을 뜻한다.

```bash
python3 summarize.py "$RUN/monitor.csv"
awk -F, 'NR <= 6 { print $1, $2, $5 }' "$RUN/monitor.csv"
tail -n 5 "$RUN/monitor.csv"
rg -ni 'memoryguard|memory limit exceeded|self-terminated|oom' "$RUN"
```

`RUN`에는 해당 실험의 `evidence/<실행ID>` 경로를 넣는다.

## 3. 원인

- **애플리케이션 보호 종료**는 RSS 상승 뒤 앱이 남긴 메모리 한도 초과·종료 메시지와 자연 종료가 이어졌을 때 판단한다. 조기 종료로 메모리를 반환해 같은 서버의 다른 서비스에 메모리 압박이 퍼지는 것을 줄일 수 있다.
- **커널/cgroup OOM kill**은 Docker의 `OOMKilled=true` 또는 권한이 있는 환경에서 해당 cgroup의 `memory.events` `oom_kill` 카운터 증가와 `journalctl -k`의 `Out of memory`·`Killed process` 기록을 확인한다. 앱의 `MEMORY_LIMIT`와 컨테이너 자원 한도는 다른 설정이다. 종료 코드 137만으로 커널 OOM을 확정할 수 없다.
- RSS 증가만으로 누수 위치를 특정할 수 없다. 부하가 끝난 뒤에도 반환되지 않는 객체를 힙 프로파일이나 소스 수준에서 찾아야 한다.

## 4. 조치 및 Before & After

| 비교 항목 | Before | After |
| --- | --- | --- |
| `MEMORY_LIMIT` | 128 | 256 |
| 호스트 워커 PID / 컨테이너 워커 PID | `2505` / `7` | `3643` / `8` |
| 컨테이너 실행 구간, UTC | `07:00:03.209`–`07:00:23.603` | `07:00:27.630`–`07:01:01.807` |
| 첫 RSS → 마지막 RSS / 최대 RSS | `11,268 → 146,164 KiB` / `146,164 KiB` | `18,128 → 274,168 KiB` / `274,168 KiB` |
| 관측한 생존 시간 | `20.394초` | `34.177초` |
| 종료 구분·코드 | `process_exit`, `1` | `process_exit`, `1` |
| MemoryGuard / Docker OOMKilled | `150 MB ≥ 128 MB` / `false` | `275 MB ≥ 256 MB` / `false` |

같은 기준으로 실제 시작부터 자연 종료까지 걸린 시간을 비교한다. 한도까지 계속 실행된 경우 해당 시점까지 생존한 것으로 기록한다. 한도 상향은 장애까지의 시간을 확보하는 임시 조치다.
