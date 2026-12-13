# [Bug] Deadlock · 스레드 간 대기로 인한 무응답 분석

## 1. 현상

동일한 제공 바이너리에서 `MULTI_THREAD_ENABLE`을 `true`에서 `false`로 바꿨다. `MEMORY_LIMIT=512`, `CPU_MAX_OCCUPY=50`, 자원 한도와 60초 관측 설정은 그대로 유지했다. `true`에서는 두 워커가 교차로 락을 기다린 채 진행을 멈췄다. `false`에서는 앱이 정상 관제 시나리오를 선택했고 스케줄러가 작업 완료를 기록했다.

## 2. 증거

- Before [설정·종료 상태](../evidence/submitted/deadlock-before/settings.json) · [자원 CSV](../evidence/submitted/deadlock-before/monitor.csv) · [스레드 상태](../evidence/submitted/deadlock-before/threads.log) · [앱 로그](../evidence/submitted/deadlock-before/stdout.log)
- After [설정·종료 상태](../evidence/submitted/deadlock-after/settings.json) · [자원 CSV](../evidence/submitted/deadlock-after/monitor.csv) · [스레드 상태](../evidence/submitted/deadlock-after/threads.log) · [앱 로그](../evidence/submitted/deadlock-after/stdout.log)

```text
2026-12-13T07:00:13.268531820Z 2026-12-13 07:00:13,265 [INFO] [AgentWorker][Worker-Thread-1] LOCK ACQUIRED: [Shared_Memory_A]. (Holding...)
2026-12-13T07:00:13.284663794Z 2026-12-13 07:00:13,283 [INFO] [AgentWorker][Worker-Thread-2] LOCK ACQUIRED: [Socket_Pool_B]. (Holding...)
2026-12-13T07:00:15.277136846Z 2026-12-13 07:00:15,276 [INFO] [AgentWorker][Worker-Thread-1] WAITING for [Socket_Pool_B]... (Status: BLOCKED)
2026-12-13T07:00:15.295778275Z 2026-12-13 07:00:15,295 [INFO] [AgentWorker][Worker-Thread-2] WAITING for [Shared_Memory_A]... (Status: BLOCKED)
2026-12-13T07:01:22.200246433Z 2026-12-13 07:01:22,199 [INFO] [Scheduler] All tasks completed.
```

`true`에서 마지막 `BLOCKED` 이후 약 `48.965초`가 지난 `07:01:04.261Z`에도 호스트 워커 PID `2499`에서 TID `2869`, `2870`이 `SNl` 상태로 남아 있었다. 마지막 `BLOCKED` 이후 모든 CSV 표본에서 구간 CPU는 `0.00%`, RSS는 `18,584 KiB`, 스레드 수는 `3`이었다. 앱의 표준 출력에는 `BLOCKED` 뒤 추가 로그가 없었다. `WCHAN`은 수집본에서 `-`로 보였다. 앱 로그는 `Worker-Thread-1/2` 이름만 기록하므로 Linux TID와 각 앱 이름의 일대일 대응은 확인할 수 없다.

| 설정 | 스레드 수집 UTC | 호스트 워커 PID | 하위 TID | RSS KiB | STAT |
| --- | --- | ---: | --- | ---: | --- |
| `true` | `07:00:15.920` | 2499 | `2869`, `2870` | 18,584 | `SNl` |
| `true` | `07:01:04.261` | 2499 | `2869`, `2870` | 18,584 | `SNl` |
| `false` | `07:01:22.939` | 5677 | `5795`, `5796` | 44,232 | `SNl` |
| `false` | `07:02:18.142` | 5677 | `5795`, `5796` | 479,504 | `SNl` |

별도 `true` 실행에서 `strace`의 `write` 호출과 컨테이너 내부 `/proc`를 함께 수집했다. TID `11`이 `Worker-Thread-1`의 `Shared_Memory_A` 획득(`07:03:50.355 UTC`)과 `Socket_Pool_B` 대기(`07:03:52.476 UTC`)를 출력했다. TID `12`는 `Worker-Thread-2`의 `Socket_Pool_B` 획득(`07:03:50.386 UTC`)과 `Shared_Memory_A` 대기(`07:03:52.497 UTC`)를 출력했다. 두 TID의 `wchan`이 `__futex_wait`였고, TID별 락 소유와 대기를 연결해 `11 → 12 → 11`을 확인했다. [스레드 이름·TID 추적](../evidence/submitted/deadlock-thread-trace/README.md)

1. `ps -p`와 종료 전 실행 상태로 PID의 생존을 확인한다. `Z`는 종료했지만 회수를 기다리는 좀비 상태다.
2. `monitor.csv`에서 같은 PID의 CPU·RSS 표본을 여러 시점에 비교한다. 앱 로그에서 마지막 진행 이벤트를 찾아 UTC 시각을 기록한다. 동일 입력이나 작업이 수행 중인지, 응답·완료 로그가 있었는지도 확인한다.
3. `threads.log`에서 PID, 대기 중인 TID, `STAT`, `WCHAN`을 같은 시간축에서 확인한다. `S`와 `futex` 계열 대기가 반복되면 락 대기 가능성을 조사한다. 정상 idle이나 조건 변수·I/O 대기에서도 진행 로그가 줄 수 있다.
4. 락 로그가 있다면 **획득한 락**과 **다음에 기다리는 락**을 각 TID에 매핑한다. 권한과 기호 정보가 있는 실습 환경에서는 스택 덤프의 Linux `LWP` 번호를 `threads.log`의 `TID`와 대응해 대기 함수와 잠금 단서를 확인한다. 스택 덤프에 UTC 수집 시각과 PID를 남긴다.

```bash
ps -p "$PID" -o pid,stat,pcpu,rss,etimes,comm
ps -L -p "$PID" -o pid,tid,pcpu,rss,stat,wchan:30,comm
rg -ni 'waiting|blocked|acquir|releas|lock|mutex' "$RUN"
```

`PID`에는 실행 중인 호스트 PID를, `RUN`에는 해당 실행 경로를 넣는다. 비교표와 이슈에는 실제 수집 시 `UTC 시각 → PID → TID/LWP → 대기 함수 → 락 식별자 → 소유 TID` 순서로 근거를 남긴다.

## 3. 원인

| 조건 | 앱 로그와 관측에서 확인한 내용 |
| --- | --- |
| 상호 배제 | 각각 `Shared_Memory_A`, `Socket_Pool_B`를 먼저 획득한 워커가 다른 워커의 획득을 막았다. |
| 점유 대기 | 각 워커가 `LOCK ACQUIRED (Holding...)`를 기록한 뒤 상대의 락에서 `BLOCKED`로 전환됐다. |
| 비선점 | 양쪽이 소유자의 해제를 기다린 상태가 관측 끝까지 이어졌다. |
| 순환 대기 | `Worker-Thread-1`은 2가 가진 `Socket_Pool_B`를, 2는 1이 가진 `Shared_Memory_A`를 기다렸다. |

`Worker-Thread-1 → Socket_Pool_B → Worker-Thread-2 → Shared_Memory_A → Worker-Thread-1`이 실제 앱 로그에서 확인된 대기 고리다. `ps -L`은 동일한 워커 프로세스와 스레드가 살아 있음을 뒷받침한다. `WCHAN=futex…`가 보이는 환경에서도 대기 위치는 단서이며, 순환은 락 소유자와 대기하는 워커를 연결해서 확인한다.

## 4. 조치 및 Before & After

| 비교 항목 | Before | After |
| --- | --- | --- |
| `MULTI_THREAD_ENABLE` | `true` | `false` |
| 호스트 워커 PID / 컨테이너 워커 PID | `2499` / `7` | `5677` / `7` |
| 실행 상태와 관측 시간 | `time_limit`, `61.944초`까지 실행 중 | `time_limit`, `60.587초`까지 실행 중 |
| 자원·TID | 차단 후 구간 CPU `0.00%`, RSS `18,584 KiB`, TID `2869`, `2870` 유지 | 스케줄러 완료 후 CPU와 RSS 변화, 최종 RSS `479,504 KiB` |
| 작업 진행 | 마지막 `BLOCKED` 뒤 `48.965초`가 지난 마지막 스레드 표본까지 추가 진행 로그 없음 | 내장 스케줄러 완료와 후속 CPU·메모리 진행 로그 |
| 락 소유·대기 관계 | 앱 로그에서 서로가 보유한 락을 기다림 | 해당 락의 `BLOCKED` 미관측 |

이 설정은 내장 교착 시나리오를 회피한다. After에도 런타임의 CPU·메모리 관제 스레드는 존재한다. 소스 수정이 가능하다면 모든 경로에서 같은 순서로 락을 획득하고, I/O와 장시간 연산을 임계 구역 밖에 둔다.
