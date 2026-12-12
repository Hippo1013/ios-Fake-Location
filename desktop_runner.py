import argparse
import os
from util.desktop import runner_lock
import json
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from util.environment import check_environment
from util.runtime import status


POLL_INTERVAL_SECONDS = 0.5


def stream_reader(stream, log_file):
    for line in iter(stream.readline, ""):
        log_file.write(line)
        log_file.flush()


def wait_for_process(process: subprocess.Popen, log_file, stop_path: Path) -> int:
    while process.poll() is None:
        if stop_path.exists():
            log_file.write("\n=== Stop requested from desktop app ===\n")
            log_file.write("Waiting for main.py to clean up location and exit...\n")
            log_file.flush()
            break
        time.sleep(POLL_INTERVAL_SECONDS)

    try:
        return process.wait(timeout=45)
    except subprocess.TimeoutExpired:
        log_file.write("\n=== Process did not exit after stop request; terminating ===\n")
        log_file.flush()
        process.terminate()
        try:
            return process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            log_file.write("\n=== Process did not terminate; killing ===\n")
            log_file.flush()
            process.kill()
            return process.wait()


def run(project_dir: Path, env_name: str, log_path: Path, stop_path: Path) -> int:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    location_path = log_path.parent / "current_location.json"
    location_path.unlink(missing_ok=True)

    os.environ["REALRUN_STATUS_PATH"] = str(log_path.parent / "status.json")
    check_environment()

    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    env["REALRUN_NONINTERACTIVE"] = "1"
    env["REALRUN_STOP_PATH"] = str(stop_path)
    env["REALRUN_LOCATION_PATH"] = str(location_path)
    env["PYTHONUNBUFFERED"] = "1"

    with log_path.open("a", encoding="utf-8", errors="replace") as log_file:
        log_file.write(f"\n=== Desktop runner started at {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
        log_file.write(f"Project: {project_dir}\n")
        log_file.write(f"Env: {env_name}\n")
        log_file.write(f"Python: {sys.executable}\n")
        log_file.write(f"Live location: {location_path}\n")
        log_file.flush()

        status("starting", "正在启动定位进程……")
        process = subprocess.Popen(
            [sys.executable, "main.py"],
            cwd=str(project_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            start_new_session=os.name != "nt",
        )

        assert process.stdout is not None
        reader = threading.Thread(target=stream_reader, args=(process.stdout, log_file), daemon=True)
        reader.start()

        exit_code = wait_for_process(process, log_file, stop_path)

        reader.join(timeout=2)
        state_path = log_path.parent / "status.json"
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = {}
        if not isinstance(state, dict):
            state = {}
        if state.get("phase") not in ("stopped", "error"):
            status("error", f"定位进程异常退出（{exit_code}），未确认位置清理完成。")
        log_file.write(f"\n=== Desktop runner exited with code {exit_code} ===\n")
        log_file.flush()
        return exit_code


def main() -> int:
    parser = argparse.ArgumentParser(description="Unprivileged runner for iOS fake location desktop launcher.")
    parser.add_argument("--project-dir", required=True)
    parser.add_argument("--env-name", default="RealRun")
    parser.add_argument("--log-path", required=True)
    parser.add_argument("--stop-path", required=True)
    args = parser.parse_args()

    log_path = Path(args.log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    os.environ["REALRUN_STATUS_PATH"] = str(log_path.parent / "status.json")
    stop_path = Path(args.stop_path)
    previous_handlers = {}
    for sig in (signal.SIGINT, signal.SIGTERM):
        previous_handlers[sig] = signal.signal(sig, lambda *_: stop_path.write_text("stop"))
    try:
        with runner_lock(log_path.parent) as acquired:
            if not acquired:
                return 1  # Another worker owns the state files; do not overwrite them.
            return run(
                project_dir=Path(args.project_dir),
                env_name=args.env_name,
                log_path=log_path,
                stop_path=Path(args.stop_path),
            )
    except Exception as exc:
        log_path = Path(args.log_path)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8", errors="replace") as log_file:
            log_file.write(f"\nRunner failed: {exc}\n")
        status("error", f"启动失败：{exc}")
        return 1
    finally:
        for sig, handler in previous_handlers.items():
            signal.signal(sig, handler)


if __name__ == "__main__":
    raise SystemExit(main())
