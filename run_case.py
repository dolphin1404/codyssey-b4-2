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
    "oom-before": (128, 50, "false"),
    "oom-after": (256, 50, "false"),
    "cpu-before": (512, 90, "false"),
    "cpu-after": (512, 50, "false"),
    "deadlock-before": (512, 50, "true"),
    "deadlock-after": (512, 50, "false"),
}
AGENT_PATH = "/opt/agent"


def docker(*args):
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=True)


def container_state(name):
    return json.loads(docker("inspect", "--format", "{{json .State}}", name).stdout)


def namespace_pid(pid):
    try:
        status = Path(f"/proc/{pid}/status").read_text()
        return next(int(line.split()[-1]) for line in status.splitlines() if line.startswith("NSpid:"))
    except (OSError, StopIteration):
        return None


def find_worker(launcher):
    children = subprocess.run(["ps", "--ppid", str(launcher), "-o", "pid=,args="],
                              capture_output=True, text=True)
    for line in children.stdout.splitlines():
        fields = line.split(maxsplit=2)
        if len(fields) > 1 and fields[1] == AGENT_PATH:
            return int(fields[0])
    return None


def stop_observer(observer):
    if observer.poll() is None:
        observer.terminate()
    try:
        observer.wait(timeout=3)
    except subprocess.TimeoutExpired:
        observer.kill()
        observer.wait()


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
        "create", "--name", name, "--user", "1000:1000", "--network", "none",
        "--memory", "768m", "--memory-swap", "768m", "--cpus", "1", "--pids-limit", "128",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
        "--tmpfs", "/tmp:rw,nosuid,size=128m,exec",
        "--mount", f"type=bind,src={binary},dst={AGENT_PATH},readonly",
        "--mount", f"type=bind,src={runtime},dst=/work",
        "--env", "TZ=UTC", "--env", "PYTHONUNBUFFERED=1",
        "--env", "AGENT_HOME=/work", "--env", "AGENT_PORT=15034",
        "--env", "AGENT_UPLOAD_DIR=/work/upload_files", "--env", "AGENT_KEY_PATH=/work/api_keys",
        "--env", "AGENT_LOG_DIR=/work/logs", "--env", f"MEMORY_LIMIT={memory}",
        "--env", f"CPU_MAX_OCCUPY={cpu}", "--env", f"MULTI_THREAD_ENABLE={threaded}",
        "python:3.11-slim", AGENT_PATH,
    ]
    (output / "command.json").write_text(json.dumps({
        "create": ["docker", *command], "start": ["docker", "start", name],
    }, indent=2) + "\n")
    observers = []
    created = False
    worker = None
    settings["launcher_pid"] = None
    settings["worker_pid"] = None
    settings["worker_pid_container"] = None
    settings["sample_source"] = "unavailable"
    try:
        docker(*command)
        created = True
        docker("start", name)
        deadline = time.monotonic() + args.seconds
        state = container_state(name)
        launcher = state["Pid"]
        settings["launcher_pid"] = launcher or None
        settings["container_started_at"] = state["StartedAt"]
        host_visible = launcher > 1 and namespace_pid(launcher) == 1
        observer_env = {**os.environ, "LC_ALL": "C", "TZ": "UTC"}
        with ((output / "monitor.csv").open("w") as monitor_log,
              (output / "threads.log").open("w", buffering=1) as thread_log,
              (output / "processes.log").open("w", buffering=1) as process_log,
              (output / "collection-errors.log").open("w", buffering=1) as errors):
            if state["Running"] and not host_visible:
                errors.write("Docker 런처 PID를 현재 호스트의 /proc에서 확인할 수 없습니다.\n")
            while state["Running"] and time.monotonic() < deadline:
                if worker is None and host_visible:
                    worker = find_worker(launcher)
                    if worker is not None:
                        pid = str(worker)
                        settings["worker_pid"] = worker
                        settings["worker_pid_container"] = namespace_pid(worker)
                        settings["sample_source"] = "host_ps"
                        observers.append(subprocess.Popen(
                            ["bash", str(ROOT / "monitor.sh"), pid, "1"],
                            stdout=monitor_log, stderr=errors, env=observer_env,
                        ))
                        if args.case.startswith("cpu-"):
                            with (output / "top.log").open("w") as top_log:
                                observers.append(subprocess.Popen(
                                    ["stdbuf", "-oL", "top", "-b", "-H", "-d", "1", "-p", pid],
                                    stdout=top_log, stderr=errors, env=observer_env,
                                ))
                if worker is not None:
                    observed_at = datetime.now(timezone.utc).isoformat() + "\n"
                    process_log.write(observed_at)
                    subprocess.run(["ps", "-p", f"{launcher},{worker}", "-o",
                                    "pid,ppid,stat,comm,args"],
                                   stdout=process_log, stderr=errors, env=observer_env)
                    thread_log.write(observed_at)
                    subprocess.run(["ps", "-L", "-p", str(worker), "-o",
                                    "pid,tid,pcpu,pmem,rss,stat,wchan:30,comm"],
                                   stdout=thread_log, stderr=errors, env=observer_env)
                time.sleep(min(1 if worker is not None else 0.2, max(0, deadline - time.monotonic())))
                state = container_state(name)
            if worker is None:
                errors.write("관측 중 애플리케이션 워커 PID를 확인하지 못했습니다.\n")
        observed_end = datetime.now(timezone.utc)
        started = datetime.fromisoformat(state["StartedAt"].replace("Z", "+00:00"))
        ended = observed_end if state["Running"] else datetime.fromisoformat(
            state["FinishedAt"].replace("Z", "+00:00"),
        )
        settings["elapsed_seconds"] = round((ended - started).total_seconds(), 3)
        settings["observation_ended_at"] = observed_end.isoformat()
        settings["observation_end"] = "time_limit" if state["Running"] else "process_exit"
        settings["state_before_stop"] = state
    finally:
        try:
            for observer in observers:
                stop_observer(observer)
            if created:
                current = container_state(name)
                settings["runner_requested_stop"] = current["Running"]
                if current["Running"]:
                    docker("stop", "--time", "3", name)
                logs = docker("logs", "--timestamps", name)
                (output / "stdout.log").write_text(logs.stdout)
                (output / "stderr.log").write_text(logs.stderr)
                settings["final_state"] = container_state(name)
                docker("rm", name)
        finally:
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
