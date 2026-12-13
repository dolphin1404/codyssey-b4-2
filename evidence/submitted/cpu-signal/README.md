# CPU Watchdog SIGTERM 보조 실험

Before와 같은 x86 바이너리 및 환경변수로 별도 실행했다. 설정은 `MEMORY_LIMIT=512`, `CPU_MAX_OCCUPY=90`, `MULTI_THREAD_ENABLE=false`다. 같은 `python:3.11-slim` 이미지에서 UID 1000, 네트워크 없음, CPU 1개, 메모리 768 MiB, 읽기 전용 루트, 모든 추가 권한 제거 상태를 유지했다. 호스트의 `strace` 6.13과 런타임 라이브러리를 컨테이너의 `/trace`에 읽기 전용으로 마운트했다.

```bash
/trace/lib/ld-linux-x86-64.so.2 --library-path /trace/lib /trace/strace -f -ttt -e trace=kill,tkill,tgkill -e signal=SIGKILL,SIGTERM -- /opt/agent
```

`-f`는 자식 프로세스까지 추적하고 `-ttt`는 Unix 시각을 초 단위 소수로 출력한다. `2026-12-13T07:03:13.614646+00:00`에 워커의 컨테이너 PID `10`에서 같은 PID로 `SIGTERM`을 보낸 호출을 확인했다. 이 보조 실행의 Docker 반환값은 `143`이었다. 일반 Before/After 비교에는 각 원본 실행의 PID와 생존 시간을 사용한다.

[앱 stdout 원본](stdout.log) · [시스템 호출 원본](strace.log) · [일반 Before 실행](../cpu-before/settings.json)
