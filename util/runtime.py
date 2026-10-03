"""Atomic runtime messages shared by the GUI and worker."""
import json
import os
import time
from pathlib import Path


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def status(phase: str, message: str) -> None:
    print(message, flush=True)
    value = os.environ.get("REALRUN_STATUS_PATH")
    if value:
        write_json(Path(value), {"phase": phase, "message": message, "timestamp": time.time(), "pid": os.getpid()})


def stop_requested() -> bool:
    value = os.environ.get("REALRUN_STOP_PATH")
    return bool(value and Path(value).exists())
