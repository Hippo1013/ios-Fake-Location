"""Platform boundaries shared by the launcher and its background process."""
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path


def app_data() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "FakeLocation"


@contextmanager
def runner_lock(directory: Path):
    """Hold an exclusive, nonblocking OS lock until the caller leaves or dies."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "runner.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except PermissionError:
                yield False
                return
        else:
            import fcntl

            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
        yield True  # Closing the handle also releases the byte-range lock.


@contextmanager
def python_options(python: Path):
    """Run external Python with its own DLLs, including from a frozen GUI."""
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    if os.name != "nt":
        yield dict(env=env, start_new_session=True)
        return
    prefix = python.parent
    paths = [prefix, prefix / "Library" / "bin", prefix / "Scripts"]
    options = dict(env=env, creationflags=subprocess.CREATE_NO_WINDOW)
    bundle = getattr(sys, "_MEIPASS", None)
    if not bundle:
        yield options
        return

    import ctypes

    inherited = [p for p in env.get("PATH", "").split(os.pathsep)
                 if p and not Path(p).is_relative_to(bundle)]
    env["PATH"] = os.pathsep.join([*map(str, paths), *inherited])
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    set_dll_dir = ctypes.windll.kernel32.SetDllDirectoryW
    set_dll_dir(None)
    try:
        yield options
    finally:
        set_dll_dir(str(bundle))
