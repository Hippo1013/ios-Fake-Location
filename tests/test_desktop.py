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
