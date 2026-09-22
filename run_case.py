"""제공 바이너리를 비특권 격리 컨테이너에서 실행하고 원본 증거를 수집한다."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid


ROOT = Path(__file__).resolve().parent
CASES = {
    "oom-before": (50, 100, "false"),
    "oom-after": (100, 100, "false"),
    "cpu-before": (512, 10, "false"),
    "cpu-after": (512, 100, "false"),
    "deadlock-before": (512, 100, "true"),
    "deadlock-after": (512, 100, "false"),
}


def docker(*args, check=True):
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=180)
    args = parser.parse_args()
    binary = args.binary.resolve()
    if not binary.is_file():
        raise ValueError("명세에 첨부된 Linux x86 실행 파일을 --binary로 지정하세요.")
    if os.getuid() != 1000:
        raise ValueError("이 실습 실행기는 UID 1000 일반 사용자로 실행하세요.")
    if not os.access(binary, os.X_OK):
        raise ValueError("제공 바이너리에 실행 권한을 먼저 부여하세요: chmod +x <파일>")
    if not 5 <= args.seconds <= 1800:
        raise ValueError("관측 시간은 5~1800초 범위여야 합니다.")
    memory, cpu, threaded = CASES[args.case]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = ROOT / "evidence" / f"{stamp}-{args.case}-{uuid.uuid4().hex[:6]}"
    runtime = output / "runtime"
    for child in ("upload_files", "api_keys", "logs"):
        (runtime / child).mkdir(parents=True, exist_ok=True)
    # 명세에 공개된 실습용 고정 문자열이며 실제 서비스 자격 증명이 아니다.
    (runtime / "api_keys" / "secret.key").write_text("agent_api_key_test\n")
    name = "codyssey-b4-" + uuid.uuid4().hex[:12]
    settings = {
        "case": args.case, "started_at": stamp,
        "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
        "MEMORY_LIMIT": memory, "CPU_MAX_OCCUPY": cpu, "MULTI_THREAD_ENABLE": threaded,
        "observation_limit_seconds": args.seconds,
        "container_memory": "768m", "container_cpus": "1", "network": "none",
    }
    (output / "settings.json").write_text(json.dumps(settings, indent=2) + "\n")
    command = [
        "run", "-d", "--name", name, "--user", "1000:1000", "--network", "none",
        "--memory", "768m", "--memory-swap", "768m", "--cpus", "1", "--pids-limit", "128",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
        "--tmpfs", "/tmp:rw,nosuid,size=128m", "--mount", f"type=bind,src={binary},dst=/opt/agent,readonly",
        "--mount", f"type=bind,src={runtime},dst=/work",
        "--env", "AGENT_HOME=/work", "--env", "AGENT_PORT=15034",
        "--env", "AGENT_UPLOAD_DIR=/work/upload_files", "--env", "AGENT_KEY_PATH=/work/api_keys",
        "--env", "AGENT_LOG_DIR=/work/logs", "--env", f"MEMORY_LIMIT={memory}",
        "--env", f"CPU_MAX_OCCUPY={cpu}", "--env", f"MULTI_THREAD_ENABLE={threaded}",
        "python:3.11-slim", "/opt/agent",
    ]
    (output / "command.json").write_text(json.dumps(["docker", *command], indent=2) + "\n")
    monitor = None
    created = False
    start = time.monotonic()
    try:
        docker(*command)
        created = True
        state = json.loads(docker("inspect", name).stdout)[0]["State"]
        pid = state["Pid"]
        with (output / "monitor.csv").open("w") as stream, (output / "threads.log").open("w") as thread_log:
            if pid > 1:
                monitor = subprocess.Popen(["bash", str(ROOT / "monitor.sh"), str(pid), "1"], stdout=stream)
            while state["Running"] and time.monotonic() - start < args.seconds:
                thread_log.write(datetime.now(timezone.utc).isoformat() + "\n")
                result = subprocess.run(["ps", "-L", "-p", str(pid), "-o",
                                         "pid,tid,pcpu,pmem,rss,stat,wchan:30,comm"],
                                        capture_output=True, text=True)
                thread_log.write(result.stdout)
                thread_log.flush()
                time.sleep(1)
                state = json.loads(docker("inspect", name).stdout)[0]["State"]
        settings["elapsed_seconds"] = round(time.monotonic() - start, 3)
        settings["observation_end"] = "time_limit" if state["Running"] else "process_exit"
        settings["state_before_stop"] = state
    finally:
        if monitor is not None:
            monitor.terminate()
            monitor.wait(timeout=5)
        if created:
            current = json.loads(docker("inspect", name).stdout)[0]["State"]
            if current["Running"]:
                docker("stop", "--time", "3", name)
            logs = docker("logs", "--timestamps", name, check=False)
            (output / "stdout.log").write_text(logs.stdout)
            (output / "stderr.log").write_text(logs.stderr)
            settings["final_state"] = json.loads(docker("inspect", name).stdout)[0]["State"]
            # 수집 목적으로 이번 실행에서 만든 컨테이너만 정리한다.
            docker("rm", name)
        (output / "settings.json").write_text(json.dumps(settings, indent=2) + "\n")
        print(output)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"오류: {error}", file=sys.stderr)
        if isinstance(error, subprocess.CalledProcessError):
            print(error.stderr, file=sys.stderr)
        sys.exit(1)
