import logging
import os
import queue
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field

from packaging.version import InvalidVersion, Version


logger = logging.getLogger(__name__)

SCRIPT_MODE_TIMEOUT_SECONDS = 60
READER_POLL_SECONDS = 0.25


@dataclass
class TunnelHandle:
    process: subprocess.Popen
    command: list[str]
    startup_logs: list[str] = field(default_factory=list)

    def is_alive(self) -> bool:
        return self.process.poll() is None

    def terminate(self, timeout: float = 5.0) -> None:
        if not self.is_alive():
            return
        self.process.terminate()
        try:
            self.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            logger.warning("tunnel process did not exit cleanly, killing it")
            self.process.kill()
            self.process.wait(timeout=timeout)


def _safe_version(version_text: str) -> Version:
    try:
        return Version(version_text)
    except InvalidVersion:
        return Version(version_text.split()[0])


def _build_candidates(product_version: str) -> list[tuple[str, list[str]]]:
    python_cmd = [sys.executable, "-m", "pymobiledevice3"]
    version = _safe_version(product_version)
    candidates: list[tuple[str, list[str]]] = []

    if version >= Version("17.4"):
        candidates.append((
            "lockdown start-tunnel",
            python_cmd + ["lockdown", "start-tunnel", "--script-mode"],
        ))

    candidates.append((
        "remote start-tunnel (quic)",
        python_cmd + ["remote", "start-tunnel", "--script-mode", "--protocol", "quic"],
    ))
    candidates.append((
        "remote start-tunnel (tcp)",
        python_cmd + ["remote", "start-tunnel", "--script-mode", "--protocol", "tcp"],
    ))

    return candidates


def _enqueue_output(stream, output_queue: queue.Queue) -> None:
    try:
        for raw_line in iter(stream.readline, ""):
            output_queue.put(raw_line.rstrip())
    finally:
        output_queue.put(None)


def _parse_rsd_line(line: str, state: dict[str, str]) -> tuple[str, int] | None:
    stripped = line.strip()
    if not stripped:
        return None

    script_mode_match = re.match(r"^(?P<host>\S+)\s+(?P<port>\d+)$", stripped)
    if script_mode_match is not None:
        return script_mode_match.group("host"), int(script_mode_match.group("port"))

    rsd_match = re.search(r"--rsd\s+(?P<host>\S+)\s+(?P<port>\d+)", stripped)
    if rsd_match is not None:
        return rsd_match.group("host"), int(rsd_match.group("port"))

    address_match = re.search(r"RSD Address:\s*(?P<host>\S+)", stripped)
    if address_match is not None:
        state["address"] = address_match.group("host")

    port_match = re.search(r"RSD Port:\s*(?P<port>\d+)", stripped)
    if port_match is not None:
        state["port"] = port_match.group("port")

    if "address" in state and "port" in state:
        return state["address"], int(state["port"])

    return None


def _wait_for_rsd(process: subprocess.Popen, output_queue: queue.Queue, startup_logs: list[str]) -> tuple[str, int]:
    deadline = time.time() + SCRIPT_MODE_TIMEOUT_SECONDS
    parse_state: dict[str, str] = {}

    while time.time() < deadline:
        try:
            line = output_queue.get(timeout=READER_POLL_SECONDS)
        except queue.Empty:
            if process.poll() is not None:
                break
            continue

        if line is None:
            if process.poll() is not None:
                break
            continue

        startup_logs.append(line)
        logger.debug(line)

        rsd = _parse_rsd_line(line, parse_state)
        if rsd is not None:
            return rsd

    if process.poll() is None:
        raise RuntimeError("tunnel command started but did not report an RSD address in time")

    exit_code = process.poll()
    recent_logs = "\n".join(startup_logs[-10:]) or "(no output)"
    raise RuntimeError(f"tunnel command exited with code {exit_code}\n{recent_logs}")


def _start_candidate(name: str, command: list[str]) -> tuple[TunnelHandle, str, int]:
    logger.info(f"trying tunnel via {name}")
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        cwd=os.getcwd(),
    )
    assert process.stdout is not None

    output_queue: queue.Queue = queue.Queue()
    startup_logs: list[str] = []
    reader = threading.Thread(target=_enqueue_output, args=(process.stdout, output_queue), daemon=True)
    reader.start()

    try:
        address, port = _wait_for_rsd(process, output_queue, startup_logs)
    except Exception:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        raise

    return TunnelHandle(process=process, command=command, startup_logs=startup_logs), address, port


def tunnel(product_version: str):
    failures: list[str] = []

    for name, command in _build_candidates(product_version):
        try:
            return _start_candidate(name, command)
        except Exception as exc:
            logger.warning(f"{name} failed: {exc}")
            failures.append(f"{name}: {exc}")

    failure_text = "\n\n".join(failures) or "no tunnel command was attempted"
    raise RuntimeError(
        "Unable to establish a pymobiledevice3 tunnel.\n"
        "Make sure the program is running in the intended Python environment and that the device is trusted and unlocked.\n\n"
        f"{failure_text}"
    )
