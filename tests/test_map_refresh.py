import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import desktop_app


class MapRefreshTests(unittest.TestCase):
    def test_repeated_idle_preview_does_not_reload(self):
        state = SimpleNamespace(map_panel=Mock(), current_location=None,
            selected_route_preview_location=lambda:(30.,120.), selected_route=lambda:'route',
            location_status=Mock())
        for _ in range(10):
            desktop_app.DesktopLauncher.load_selected_route_preview(state)
        state.map_panel.set_center.assert_called_once_with(30.,120.,force=True)
        state.selected_route = lambda:'other'
        desktop_app.DesktopLauncher.load_selected_route_preview(state)
        self.assertEqual(state.map_panel.set_center.call_count, 2)

    def test_stale_sample_updates_label_without_moving_marker_again(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'location.json'
            path.write_text(json.dumps(dict(lat=30,lng=120,timestamp=time.time()-5)))
            state = SimpleNamespace(map_panel=Mock(),current_location=None,
                location_status=Mock(),last_location_mtime=0)
            with patch.object(desktop_app,'LOCATION_PATH',path):
                desktop_app.DesktopLauncher.refresh_live_location(state)
                desktop_app.DesktopLauncher.refresh_live_location(state)
            state.map_panel.set_position.assert_called_once_with(30.,120.)
            self.assertIn('更新延迟',state.location_status.setText.call_args.args[0])

    def test_partial_sample_never_moves_marker(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'location.json';path.write_text('{')
            state=SimpleNamespace(map_panel=Mock())
            with patch.object(desktop_app,'LOCATION_PATH',path):
                desktop_app.DesktopLauncher.refresh_live_location(state)
            state.map_panel.set_position.assert_not_called()
