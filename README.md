# Linux 프로세스 장애 분석

Codyssey 미션 B4-2. 실행 중인 `agent-leak-app`의 메모리 보호 종료, CPU Watchdog 종료, 스레드 교착을 Linux 관제 데이터와 앱 로그로 추적한다.

| 평가에서 먼저 열 화면 | 확인할 내용 |
| --- | --- |
| [OOM](reports/oom.md) | RSS 증가, MemoryGuard, `MEMORY_LIMIT` 변경 전후 생존 시간 |
| [CPU](reports/cpu.md) | 앱 내부 부하와 Linux CPU 실측, Watchdog 종료 여부 |
| [Deadlock](reports/deadlock.md) | 살아 있는 PID, 로그 정체, 두 워커의 락 보유·대기 관계 |
| [동료평가 답변](reports/evaluation.md) | 20개 문항의 코드 위치, 설명 예시와 운영 개선안 |
| [스케줄링 보너스](reports/scheduling.md) | 실제 작업 로그에서 관측한 Round Robin·FCFS 패턴 |

## Mac에서 OrbStack으로 바로 실행

OrbStack을 켜고 macOS 터미널에서 아래 명령을 실행한다. 기존 폴더를 그대로 두고 새 폴더에 최신 `main`을 받는다. ZIP으로 받으려면 최신 ZIP을 풀고 새 폴더에서 `bash demo.sh`를 실행한다. [최신 저장소 ZIP](https://github.com/dolphin1404/codyssey-b4-2/archive/refs/heads/main.zip)

```bash
git clone https://github.com/dolphin1404/codyssey-b4-2.git codyssey-b4-2-demo
cd codyssey-b4-2-demo
bash demo.sh
```

이미 `git clone`으로 받은 `main` 폴더에서는 `git pull --ff-only`로 갱신하고 `bash demo.sh`를 실행한다.

기본 실행은 `oom-before`다. 터미널에 앱 로그가 표시된다. 먼저 `Agent READY`로 시작을 확인한 다음 `MemoryGuard` 메시지에서 메모리 한도 초과와 자체 종료를 확인한다. 실행 로그와 종료 결과는 `evidence/demo/` 아래에 저장된다.

스크립트는 다운로드한 미션 실행 파일이나 ZIP을 먼저 찾는다. 파일이 없으면 아래에 링크된 공개 미션 ZIP을 다운로드한다. OrbStack 엔진의 아키텍처에 맞는 Linux 실행 파일을 골라 SHA-256을 확인한다. 시연 전에 파일과 이미지만 받아두려면 `bash demo.sh prepare`를 실행한다.

```bash
bash demo.sh oom-after
bash demo.sh cpu-before
bash demo.sh cpu-after
bash demo.sh deadlock-before
bash demo.sh deadlock-after
```

macOS에서 `orbstack` 컨텍스트가 등록돼 있으면 스크립트가 우선 사용한다. Docker 연결 오류가 나면 OrbStack이 켜져 있는지 확인하고 `docker context ls`로 컨텍스트를 확인한다. 터미널의 기본 컨텍스트도 OrbStack으로 바꾸려면 `docker context use orbstack`을 실행한다.

평가에 제출한 PID·RSS·CPU·스레드 관제 데이터는 아래 Linux 방식으로 수집했다. Mac에서는 위 명령으로 앱의 재현 로그를 보여주고, 실제 관제 수치는 [제출 증거](evidence/submitted/)에서 열 수 있다.

## Linux에서 평가 증거 재현

Linux x86-64 (UID 1000 일반 사용자), Python 3.10 이상, Bash, procps의 `ps`와 `top`, Docker가 필요하다. Docker 데몬과 실행기에서 같은 호스트 PID를 볼 수 있어야 한다. 미션 ZIP의 Linux x86 파일을 `vendor/`에 두고 실행 권한을 부여한다. 앱은 네트워크와 외부 공개 포트 없이 컨테이너 내부의 15034 포트를 바인딩한다.

```bash
docker pull python:3.11-slim
chmod +x vendor/agent-leak-app-x86
for case in oom-before oom-after cpu-before cpu-after deadlock-before deadlock-after; do
    python3 run_case.py "$case" --binary vendor/agent-leak-app-x86 --seconds 60
done
python3 summarize.py evidence/<실행-폴더>/monitor.csv
```

각 쌍에서 바이너리, 관측 시간, Docker 자원 제한과 다른 환경변수를 고정한다. OOM에서 `MEMORY_LIMIT` 128 → 256, CPU에서 `CPU_MAX_OCCUPY` 90 → 50, Deadlock에서 `MULTI_THREAD_ENABLE` `true` → `false`를 각각 비교한다. 실행기의 [`CASES`](run_case.py)에서 전체 조합을 확인할 수 있다.

이미지는 CPU 1개, 메모리 768MiB, PID 128개로 제한한다. 루트 파일시스템은 읽기 전용이고 앱 데이터는 실행별 `runtime/`에 쓴다. 번들 라이브러리의 실행 매핑에 필요한 `/tmp`만 크기가 제한된 실행 가능 tmpfs로 지정한다. 이미지 준비, 권한, 라이브러리 오류가 발생하면 앱의 시작 여부부터 확인한다.

실행에 사용한 x86 파일의 SHA-256은 `7e0a19cfa80ece6b547a5008273661f0d4d71e526e96b51e0d0f341dd1bb3e40`이다. 공식 첨부 대신 동일 미션의 공개 ZIP 사본에서 추출했고, 독립 저장소가 공개한 x86 해시와 일치함을 확인했다. 바이너리는 `vendor/`에 보관한다. [ZIP 사본](https://github.com/MetaStudy999/codyssey-ai-team-tools-linux-diagnostics/blob/c63ffecefe53de57eb2a83cba88792a1f3d97110/agent-app-leak.zip) · [공개 SHA-256](https://github.com/maebsy/linux-incident-analysis/blob/43cf89d9cf27331c495b616e3b58a1a9575e2f0e/bin/SHA256SUMS)

## 관제 도구와 출력

```bash
bash monitor.sh PID 1 > monitor.csv
ps -L -p PID -o pid,tid,pcpu,pmem,rss,stat,wchan:30,comm
top -b -H -d 1 -n 3 -p PID
```

실습은 1초 주기로 수집한다. CSV에는 UTC 시각, PID, `ps`의 수명 평균 CPU, 메모리 비율, RSS(KiB), 스레드 수, 프로세스 상태, 프로세스 경과 시간(초), OS 구간 CPU(%)가 기록된다. 구간 CPU는 인접한 두 표본 사이 `/proc/<pid>/stat`의 사용자·커널 CPU 틱 증가분을 실제 경과 시간으로 나눈 값이다. 1코어가 100%이며 첫 표본의 구간 CPU는 비어 있다. `top`의 `-b`는 파일에 쓰기 좋은 배치 모드, `-H`는 스레드 표시, `-d 1`은 1초 간격, `-n 3`은 3회 출력, `-p`는 대상 PID 지정이다. `top`에서 두 번째 화면부터 구간을 비교한다.

## 증거 읽는 순서

1. `settings.json`에서 설정, 바이너리 해시, 시작 PID, 관제 대상 PID와 종료 상태를 확인한다.
2. `monitor.csv`에서 같은 PID의 RSS와 CPU를 시간순으로 읽는다. `processes.log`와 `threads.log`에서 시작 프로세스와 작업 프로세스, PID·TID, STAT·WCHAN을 대조한다.
3. `stdout.log`·`stderr.log`에서 UTC 시각과 핵심 문구를 맞춘다. CPU의 앱 내부 부하와 Linux 실측은 각각의 값을 읽는다.
4. `observation_end`와 `state_before_stop`으로 자체 종료와 관측 종료 시점의 생존을 구분한다. `time_limit`에서 살아 있던 경우 관측 시간은 생존 시간의 하한이다.

`evidence/<실행-폴더>/`에는 실행 결과와 런타임 디렉터리가 생긴다. 제출에 사용한 증거는 [evidence/submitted](evidence/submitted/)에 보관한다. `*-signal` 폴더는 종료 신호를 확인한 별도 실행이다. 바이너리·키 파일·런타임 작업 데이터는 Git에서 제외한다. 핵심 UTC·PID·로그 발췌는 세 Markdown 보고서에서도 바로 볼 수 있다.
