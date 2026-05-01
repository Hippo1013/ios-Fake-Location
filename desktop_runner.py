import argparse
import os
import subprocess
import sys
import threading
import time
from pathlib import Path


POLL_INTERVAL_SECONDS = 0.5


def find_conda_bat() -> Path:
    candidates = []

    conda_bat = os.environ.get("CONDA_BAT")
    if conda_bat:
        candidates.append(Path(conda_bat))

    conda_exe = os.environ.get("CONDA_EXE")
    if conda_exe:
        candidates.append(Path(conda_exe).parent / "conda.bat")

    user_profile = Path(os.environ.get("USERPROFILE", ""))
    candidates.extend([
        user_profile / "anaconda3" / "condabin" / "conda.bat",
        user_profile / "miniconda3" / "condabin" / "conda.bat",
        Path(r"C:\ProgramData\anaconda3\condabin\conda.bat"),
        Path(r"C:\ProgramData\miniconda3\condabin\conda.bat"),
        Path(r"D:\Anaconda\condabin\conda.bat"),
    ])

    for candidate in candidates:
        if candidate and candidate.exists():
            return candidate

    raise FileNotFoundError("conda.bat not found")


def stream_reader(stream, log_file):
    for line in iter(stream.readline, ""):
        log_file.write(line)
        log_file.flush()


def run(project_dir: Path, env_name: str, log_path: Path, stop_path: Path) -> int:
    conda_bat = find_conda_bat()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    stop_path.unlink(missing_ok=True)

    command_file = log_path.parent / "run_main.cmd"
    command_file.write_text(
        "\n".join([
            "@echo off",
            'set "REALRUN_NONINTERACTIVE=1"',
            f'set "REALRUN_STOP_PATH={stop_path}"',
            f'call "{conda_bat}" activate "{env_name}"',
            f'cd /d "{project_dir}"',
            "python main.py",
            "",
        ]),
        encoding="utf-8",
    )

    with log_path.open("a", encoding="utf-8", errors="replace") as log_file:
        log_file.write(f"\n=== Desktop runner started at {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
        log_file.write(f"Project: {project_dir}\n")
        log_file.write(f"Env: {env_name}\n")
        log_file.write(f"Command file: {command_file}\n\n")
        log_file.flush()

        process = subprocess.Popen(
            ["cmd.exe", "/d", "/c", str(command_file)],
            cwd=str(project_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )

        assert process.stdout is not None
        reader = threading.Thread(target=stream_reader, args=(process.stdout, log_file), daemon=True)
        reader.start()

        while process.poll() is None:
            if stop_path.exists():
                log_file.write("\n=== Stop requested from desktop app ===\n")
                log_file.write("Waiting for main.py to clean up location and exit...\n")
                log_file.flush()
                break
            time.sleep(POLL_INTERVAL_SECONDS)

        try:
            exit_code = process.wait(timeout=45)
        except subprocess.TimeoutExpired:
            log_file.write("\n=== Process did not exit after stop request; terminating ===\n")
            log_file.flush()
            process.terminate()
            try:
                exit_code = process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                log_file.write("\n=== Process did not terminate; killing ===\n")
                log_file.flush()
                process.kill()
                exit_code = process.wait()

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
