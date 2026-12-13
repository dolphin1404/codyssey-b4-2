# 보너스. 기동 로그에서 작업 스케줄링 추론

두 정상 실행에서 애플리케이션은 `Thread-A`, `Thread-B`, `Thread-C` 순으로 작업을 등록했다. `cpu-after`에서는 세 작업이 번갈아 진행되는 Round Robin(RR) 패턴, `deadlock-after`에서는 한 작업을 끝내고 다음 작업을 시작하는 FCFS 패턴이 관측됐다. 두 실행의 바이너리 SHA-256과 세 실습 환경변수는 같았다. 모드 선택 기준은 로그에 표시되지 않았다. [CPU 설정](../evidence/submitted/cpu-after/settings.json) · [Deadlock 설정](../evidence/submitted/deadlock-after/settings.json)

## 관측 타임라인

2026-12-13 UTC 기준이다. 시간은 앱 로그의 밀리초까지 표시했다.

| 실행 | 로그로 확인한 작업 순서 | 관측과 일치하는 정책 |
| --- | --- | --- |
| `cpu-after` | 07:00:51.892 등록 → A·B·C 순서로 40%에서 `Preempted` → 07:00:52.388부터 A·B·C 순으로 재개하고 80%에서 다시 교대 → 07:00:52.866부터 A·B·C 순으로 100% 도달 → 07:00:53.023 `All tasks completed.` | RR |
| `deadlock-after` | 07:01:21.387 등록·A 시작 → 07:01:21.633 A 완료 → 07:01:21.688 B 시작 → 07:01:21.892 B 완료 → 07:01:21.943 C 시작 → 07:01:22.148 C 완료 → 07:01:22.199 `All tasks completed.` | FCFS |

두 정상 실행의 원본 로그에서 `[Scheduler]`와 `[Thread-A/B/C]` 행을 확인했다. 나머지 네 장애 실험의 stdout에는 작업 등록이나 `[Scheduler]` 기록이 남지 않아 정책 추론에 쓸 작업 순서가 없었다. [CPU After](../evidence/submitted/cpu-after/stdout.log) · [Deadlock After](../evidence/submitted/deadlock-after/stdout.log) · [OOM Before](../evidence/submitted/oom-before/stdout.log) · [OOM After](../evidence/submitted/oom-after/stdout.log) · [CPU Before](../evidence/submitted/cpu-before/stdout.log) · [Deadlock Before](../evidence/submitted/deadlock-before/stdout.log)

## 다른 정책으로도 설명할 수 있나

| 정책 | 로그에서 기대하는 패턴 | 장단점 |
| --- | --- | --- |
| FCFS | 도착 순서대로 각 작업을 끝낸 뒤 다음 작업을 실행 | 구현이 단순하고 전환이 적다. 긴 선행 작업은 뒤의 짧은 작업도 지연시킨다. |
| Round Robin | 작업별 실행 차례를 주고 아직 끝나지 않으면 다음 라운드에서 재개 | 여러 작업에 빠르게 첫 차례를 준다. 할당 시간이 짧으면 전환 비용이 늘어난다. |
| 우선순위 | 준비된 작업 중 우선순위가 높은 작업을 먼저 실행 | 긴급 작업의 지연을 줄인다. 낮은 우선순위 작업에는 기아가 생길 수 있다. |

등록 순서와 고정 우선순위가 우연히 같다면 `deadlock-after`와 같은 순서가 나올 수 있다. `cpu-after`는 반복 교대와 진행률 복원까지 보여 RR 해석과 일치한다. RR은 대화형 작업에 고르게 실행 기회를 주는 데, FCFS는 처리 시간이 비슷한 배치 큐에, 우선순위 방식은 긴급 요청과 일반 요청을 함께 처리하는 서비스에 적합하다. 로그에는 작업별 우선순위와 실제 CPU 실행 시간이 없으므로 고정 시간 할당량은 미확인이다. 두 가설을 추가 검증하려면 작업 등록 순서와 우선순위를 독립적으로 바꿔 작업 시작·중단·재개 순서를 다시 수집한다. 이 보고서의 추론 범위는 앱의 `[Scheduler]` 동작이다. Linux 커널의 스케줄링 정책은 OS 차원의 측정이 필요하다.
