import argparse
import os
import shlex
import subprocess
import sys
import threading
import time
from pathlib import Path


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
    stop_path.unlink(missing_ok=True)
    location_path = log_path.parent / "current_location.json"
    location_path.unlink(missing_ok=True)

    command_file = log_path.parent / "run_main.sh"
    command_file.write_text(
        "\n".join([
            "#!/bin/sh",
            "set -e",
            'export REALRUN_NONINTERACTIVE="1"',
            f"export REALRUN_STOP_PATH={shlex.quote(str(stop_path))}",
            f"export REALRUN_LOCATION_PATH={shlex.quote(str(location_path))}",
            f"cd {shlex.quote(str(project_dir))}",
            f"exec {shlex.quote(sys.executable)} main.py",
            "",
        ]),
        encoding="utf-8",
    )
    command_file.chmod(0o755)

    env = os.environ.copy()
    env["REALRUN_NONINTERACTIVE"] = "1"
    env["REALRUN_STOP_PATH"] = str(stop_path)
    env["REALRUN_LOCATION_PATH"] = str(location_path)

    with log_path.open("a", encoding="utf-8", errors="replace") as log_file:
        log_file.write(f"\n=== Desktop runner started at {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
        log_file.write(f"Project: {project_dir}\n")
        log_file.write(f"Env: {env_name}\n")
        log_file.write(f"Python: {sys.executable}\n")
        log_file.write(f"Live location: {location_path}\n")
        log_file.write(f"Command file: {command_file}\n\n")
        log_file.flush()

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
            start_new_session=True,
        )

        assert process.stdout is not None
        reader = threading.Thread(target=stream_reader, args=(process.stdout, log_file), daemon=True)
        reader.start()

        exit_code = wait_for_process(process, log_file, stop_path)

        reader.join(timeout=2)
        log_file.write(f"\n=== Desktop runner exited with code {exit_code} ===\n")
        log_file.flush()
        return exit_code


def main() -> int:
    parser = argparse.ArgumentParser(description="Elevated runner for iOS fake location desktop launcher.")
    parser.add_argument("--project-dir", required=True)
    parser.add_argument("--env-name", default="RealRun")
    parser.add_argument("--log-path", required=True)
    parser.add_argument("--stop-path", required=True)
    args = parser.parse_args()

    try:
        return run(
            project_dir=Path(args.project_dir),
            env_name=args.env_name,
            log_path=Path(args.log_path),
            stop_path=Path(args.stop_path),
        )
    except Exception as exc:
        log_path = Path(args.log_path)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8", errors="replace") as log_file:
            log_file.write(f"\nRunner failed: {exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
