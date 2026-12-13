"""컨테이너 안에서 제공 앱을 직접 실행하고 종료 상태를 보여준다."""

import argparse
import os
from pathlib import Path
import signal
import subprocess
import time

from run_case import AGENT_PATH, CASES


WORK = Path("/work")
STOP_GRACE_SECONDS = 3


class StopRequested(Exception):
    def __init__(self, signum):
        self.signum = signum


def request_stop(signum, _frame):
    raise StopRequested(signum)


def stop_app(app):
    """이 실행에서 만든 프로세스 그룹만 종료한다."""
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, signal.SIG_IGN)
    try:
        os.killpg(app.pid, signal.SIGTERM)
    except ProcessLookupError:
        return app.wait()
    try:
        return app.wait(timeout=STOP_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(app.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return app.wait()


def observation_seconds(value):
    try:
        seconds = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("관측 시간은 정수여야 합니다.") from None
    if not 5 <= seconds <= 1800:
        raise argparse.ArgumentTypeError("관측 시간은 5~1800초 범위여야 합니다.")
    return seconds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES, help="실행할 실습")
    parser.add_argument("seconds", type=observation_seconds, help="최대 관측 시간(초)")
    args = parser.parse_args()
    memory, cpu, threaded = CASES[args.case]
    upload_dir = WORK / "upload_files"
    key_dir = WORK / "api_keys"
    log_dir = WORK / "logs"
    try:
        for directory in (upload_dir, key_dir, log_dir):
            directory.mkdir(exist_ok=True)
        (key_dir / "secret.key").write_text("agent_api_key_test\n", encoding="utf-8")
    except OSError as error:
        print(f"[데모] 실행 디렉터리 준비 오류 ({error})", flush=True)
        return 1

    env = {
        **os.environ,
        "TZ": "UTC",
        "PYTHONUNBUFFERED": "1",
        "AGENT_HOME": str(WORK),
        "AGENT_PORT": "15034",
        "AGENT_UPLOAD_DIR": str(upload_dir),
        "AGENT_KEY_PATH": str(key_dir),
        "AGENT_LOG_DIR": str(log_dir),
        "MEMORY_LIMIT": str(memory),
        "CPU_MAX_OCCUPY": str(cpu),
        "MULTI_THREAD_ENABLE": threaded,
    }
    print(
        f"[데모] {args.case}, 최대 {args.seconds}초 관측 "
        f"(MEMORY_LIMIT={memory}, CPU_MAX_OCCUPY={cpu}, MULTI_THREAD_ENABLE={threaded})",
        flush=True,
    )
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, request_stop)

    app = None
    started = time.monotonic()
    try:
        app = subprocess.Popen([AGENT_PATH], env=env, cwd=WORK, start_new_session=True)
        returncode = app.wait(timeout=args.seconds)
        elapsed = time.monotonic() - started
        outcome = "앱 종료를 관측했습니다."
    except subprocess.TimeoutExpired:
        elapsed = time.monotonic() - started
        returncode = stop_app(app)
        outcome = "관측 시간이 끝나 실행기가 종료했습니다."
    except StopRequested as error:
        if app is not None:
            stop_app(app)
        print("[데모] 중단 요청으로 관측을 종료했습니다.", flush=True)
        return 128 + error.signum
    except OSError as error:
        print(f"[데모] 앱 실행 오류 ({error})", flush=True)
        return 1

    if returncode < 0:
        status = f"{128 - returncode} ({signal.Signals(-returncode).name})"
    else:
        status = str(returncode)
    print(f"[데모] {outcome} 관측 {elapsed:.1f}초, 앱 런처 종료 코드 {status}", flush=True)

    app_log = log_dir / "agent_app.log"
    try:
        if "Agent listening at port 15034" in app_log.read_text(encoding="utf-8", errors="replace"):
            return 0
    except OSError:
        pass
    print("[데모] 앱 기동 완료를 확인하지 못했습니다. 위의 앱 로그를 확인하세요.", flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
