# Linux 프로세스 장애 분석

제공된 `agent-app-leak` 바이너리의 OOM, CPU Watchdog, Deadlock을 관찰하는 실습.
보너스인 스케줄링 알고리즘 추론은 포함하지 않는다.

**현재 상태:** 도구와 비교 계획은 준비됐지만 실제 바이너리 실행/장애 분석은 미완료다.
2026-09-22 로드맵 명세를 읽었으며 첨부 `agent-app-leak.zip` 링크를 클릭해도
다운로드가 시작되지 않았다. 바이너리를 직접 만들거나 예시 로그를 실제 증거로 사용하지 않았다.
`reports/`는 수집 전 계획이다. 실제 결과를 채우기 전에는 완료 보고서로 제출하지 않는다.

## 환경

Linux x86_64, Python 3.10 이상, Bash, ps, Docker가 필요하다.
명세의 zip을 받아 x86 실행 파일을 `vendor/`에 두고 실행 권한을 부여한다.
바이너리는 디컴파일하지 않는다. 배포 권한이 확인되지 않은 원본 파일은 커밋하지 않는다.

```bash
docker pull python:3.11-slim
chmod +x vendor/agent-app-leak-x86
python3 run_case.py oom-before --binary vendor/agent-app-leak-x86 --seconds 180
python3 run_case.py oom-after --binary vendor/agent-app-leak-x86 --seconds 180
python3 run_case.py cpu-before --binary vendor/agent-app-leak-x86 --seconds 180
python3 run_case.py cpu-after --binary vendor/agent-app-leak-x86 --seconds 180
python3 run_case.py deadlock-before --binary vendor/agent-app-leak-x86 --seconds 180
python3 run_case.py deadlock-after --binary vendor/agent-app-leak-x86 --seconds 180
python3 summarize.py evidence/RUN/monitor.csv
```

실제 첨부 파일명이 다르면 `--binary` 경로를 바꾼다. 기동 로그에서 라이브러리 부족 등
실행 환경 오류가 나오면 장애 실험과 구분하여 환경부터 해결한다.
기본 관측 시간에 증상이 나타나지 않으면 동일 설정으로 시간을 늘려 비교한다.
관측 전에 포트 15034를 컨테이너 내부에서 바인딩할 수 있다. 외부 포트는 노출하지 않는다.

컨테이너는 일반 사용자(UID 1000), 읽기 전용 루트, 네트워크 없음, CPU 1개,
메모리 768MiB, PID 128개 제한을 사용한다. 제공 앱은 지정한 runtime 폴더만 쓸 수 있다.
명세가 요구하는 환경변수, 디렉터리, 고정 실습 키 문자열은 실행별로 준비한다.
runtime 폴더는 호스트 사용자 소유이므로 이 스크립트는 UID 1000 사용자를 전제로 한다.
이미지 및 바이너리 아키텍처도 호스트와 일치해야 한다.

## 결과물

`evidence/<UTC시각>-<case>-<식별자>/` 아래에 원본 관제 CSV, 스레드 로그,
stdout/stderr, 설정 및 종료 상태가 저장된다. 실험 후 해당 컨테이너만 삭제하며
수집 파일은 유지한다. 관측 시간 제한으로 종료한 경우를 자연 장애 종료와 구분한다.
실제 로그를 검토해 개인정보/민감 경로를 정리한 후 증거로 커밋한다.

- [OOM 리포트](reports/oom.md)
- [CPU 리포트](reports/cpu.md)
- [Deadlock 리포트](reports/deadlock.md)

각 보고서는 현상 → 증거 → 원인 → 조치 및 Before/After 순서다.
필수 증거를 확보하면 GitHub Issue 본문으로도 사용할 수 있다.
