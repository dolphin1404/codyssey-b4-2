# Deadlock 스레드 식별 보조 실험

일반 Before와 같은 바이너리를 같은 격리 환경에서 `MEMORY_LIMIT=512`, `CPU_MAX_OCCUPY=50`, `MULTI_THREAD_ENABLE=true`로 실행했다. 컨테이너에 호스트 `strace` 6.13과 라이브러리를 읽기 전용으로 마운트했다. `strace -f -ttt -s 180 -e trace=write,futex -- /opt/agent` 중 락 보유·대기 로그의 표준 출력 쓰기 호출 네 줄을 발췌했다. 이 발췌의 PID 접두사는 해당 호출을 실행한 컨테이너 스레드의 TID다.

```text
2026-12-13T07:03:50.414436801Z [pid    11] 1797145430.413540 write(1, "2026-12-13 07:03:50,355 [INFO] [AgentWorker][Worker-Thread-1] LOCK ACQUIRED: [Shared_Memory_A]. (Holding...)\n", 109) = 109
2026-12-13T07:03:50.435883407Z [pid    12] 1797145430.432845 write(1, "2026-12-13 07:03:50,386 [INFO] [AgentWorker][Worker-Thread-2] LOCK ACQUIRED: [Socket_Pool_B]. (Holding...)\n", 107) = 107
2026-12-13T07:03:52.488246966Z [pid    11] 1797145432.487942 write(1, "2026-12-13 07:03:52,476 [INFO] [AgentWorker][Worker-Thread-1] WAITING for [Socket_Pool_B]... (Status: BLOCKED)\n", 111) = 111
2026-12-13T07:03:52.500807467Z [pid    12] 1797145432.500048 write(1, "2026-12-13 07:03:52,497 [INFO] [AgentWorker][Worker-Thread-2] WAITING for [Shared_Memory_A]... (Status: BLOCKED)\n", 113) = 113
```

따라서 이 실행에서 TID 11은 `Worker-Thread-1`이고 `Shared_Memory_A`를 보유한 채 `Socket_Pool_B`를 기다렸다. TID 12는 `Worker-Thread-2`이고 `Socket_Pool_B`를 보유한 채 `Shared_Memory_A`를 기다렸다.

두 `BLOCKED` 로그 이후인 `2026-12-13 07:03:54 UTC`에 컨테이너 안에서 `/proc/<pid>/task/<tid>/wchan`을 읽어 두 TID 모두 futex를 기다리는 것을 확인했다. 다음은 해당 두 줄의 발췌다.

```text
task/11: __futex_wait
task/12: __futex_wait
```

커널의 futex 대기는 잠들어 있는 이유를 보여준다. 순환 관계는 로그를 쓴 스레드의 TID와 두 락의 보유·대기 기록으로 판단했다. [일반 Before의 호스트 스레드 로그](../deadlock-before/threads.log)
