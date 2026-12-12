"""Open the actual frozen window with isolated settings and no physical phone."""
import os
from pathlib import Path
import subprocess
import tempfile

with tempfile.TemporaryDirectory() as root:
    local = Path(root) / "用户 数据"
    local.mkdir()
    result = subprocess.run(
        [r"dist\FakeLocation\FakeLocation.exe", "--smoke-test"],
        env=dict(os.environ, LOCALAPPDATA=str(local), QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu"),
        timeout=90,
    )
    result.check_returncode()
    project = local / "FakeLocation" / "project"
    for route in Path.cwd().glob("*_route.txt"):
        if (project / route.name).read_bytes() != route.read_bytes():
            raise RuntimeError(f"Bundled route mismatch: {route.name}")
