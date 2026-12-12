import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import desktop_app
from util.desktop import runner_lock
from util.runtime import write_json


class DesktopTests(unittest.TestCase):
    def test_process_lock_and_release(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            command = [sys.executable, "-c",
                       "from pathlib import Path; from util.desktop import runner_lock; import sys\n"
                       "with runner_lock(Path(sys.argv[1])) as acquired: print(acquired)", root]
            with runner_lock(directory) as acquired:
                self.assertTrue(acquired)
                self.assertEqual(subprocess.check_output(command).strip(), b"False")
            self.assertEqual(subprocess.check_output(command).strip(), b"True")

    def test_bundle_refresh_preserves_local_changes(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {"LOCALAPPDATA": root}):
            bundle = Path(__file__).resolve().parents[1]
            project = desktop_app.prepare_runtime_project(bundle)
            self.assertEqual({p.name for p in bundle.glob("*_route.txt")},
                             {p.name for p in project.glob("*_route.txt")})
            self.assertTrue((project / "assets/map/live_map.html").is_file())
            for name in ("config.yaml", "YQ_route.txt", "测试_route.txt", "main.py"):
                (project / name).write_text("local")
            desktop_app.prepare_runtime_project(bundle)
            for name in ("config.yaml", "YQ_route.txt", "测试_route.txt"):
                self.assertEqual((project / name).read_text(), "local")
            self.assertEqual((project / "main.py").read_bytes(), (bundle / "main.py").read_bytes())

    def test_transient_sharing_violation(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "位置.json"
            replace = Path.replace
            attempts = []
            def busy_once(source, target):
                attempts.append(target)
                if len(attempts) == 1:
                    raise PermissionError()
                return replace(source, target)
            with patch.object(Path, "replace", busy_once):
                write_json(path, {"message": "启动"})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"message": "启动"})
            self.assertEqual(len(attempts), 2)

    def test_runner_stop_during_simulated_device_wait(self):
        import time

        with tempfile.TemporaryDirectory() as root:
            project = Path(root) / "测试 目录"
            project.mkdir()
            state = project / ".desktop_state"
            log = state / "run.log"
            stop = state / "stop.request"
            status = state / "status.json"
            # Exercise both subprocesses, the real event loop and the stop file.
            # Replace only the USB session so this never touches a connected phone.
            source = Path(__file__).resolve().parents[1]
            (project / "main.py").write_text(f"""
import asyncio
import sys
sys.path.insert(0, {str(source)!r})
import main

async def wait_for_phone():
    main.status("waiting", "等待设备")
    await asyncio.Event().wait()

main.run_session = wait_for_phone
raise SystemExit(main.main())
""", encoding="utf-8")
            with subprocess.Popen([
                sys.executable, str(source / "desktop_runner.py"),
                "--project-dir", str(project), "--log-path", str(log), "--stop-path", str(stop),
            ], stdout=subprocess.DEVNULL) as runner:
                try:
                    deadline = time.monotonic() + 25
                    while runner.poll() is None and time.monotonic() < deadline:
                        if status.exists() and json.loads(status.read_text(encoding="utf-8"))["phase"] == "waiting":
                            break
                        time.sleep(0.05)
                    else:
                        self.fail(log.read_text(encoding="utf-8") if log.exists() else "No runner log")
                    with runner_lock(state) as acquired:
                        self.assertFalse(acquired)
                finally:
                    state.mkdir(exist_ok=True)
                    stop.touch()
                    try:
                        runner.wait(timeout=12)
                    except subprocess.TimeoutExpired:
                        runner.kill()
                        raise
            self.assertEqual(runner.returncode, 0)
            self.assertEqual(json.loads(status.read_text(encoding="utf-8"))["phase"], "stopped")
            self.assertIn("等待设备", log.read_text(encoding="utf-8"))


class WindowsConnectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_apple_service(self):
        from driver import connect

        with patch.object(connect, "list_devices", side_effect=connect.ConnectionFailedToUsbmuxdError):
            with self.assertRaisesRegex(RuntimeError, "Apple Mobile Device Service"):
                await connect.get_usbmux_lockdownclient()

    async def test_unavailable_remote_pairing(self):
        from init import tunnel
        from unittest.mock import AsyncMock

        handle = AsyncMock()
        handle.aopen.side_effect = tunnel.UserspaceTunnelUnavailableError("missing")
        with patch.object(tunnel, "PreferredRsdTunnel", return_value=handle):
            with self.assertRaisesRegex(RuntimeError, "Bonjour"):
                async with tunnel.tunnel("device"):
                    self.fail("Unexpected tunnel")
        handle.aclose.assert_awaited_once()
