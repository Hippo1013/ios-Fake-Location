# Agent Guide

This project is the macOS desktop branch of Fake Location. Keep changes focused on the macOS workflow unless the user explicitly asks for cross-platform work.

## Environment

- Work in the `RealRun` conda environment.
- Prefer `requirements.txt` as the single dependency source.
- Use Python 3.11.
- The app is PySide6 based and packaged with `FakeLocation-macos.spec`.
- Do not restore removed Windows launcher files.

## Runtime Model

- `desktop_app.py` owns the GUI.
- `desktop_runner.py` starts `main.py` without elevation and holds the runtime lock.
- `main.py` owns one asyncio loop for device connection, the classic USB or no-root RSD connection, developer image preparation, location simulation, and stop cleanup.
- `driver/backend.py` selects classic location for iOS < 17 and RSD/DVT for iOS 17+. Only query Developer Mode when the provider reports it exists.
- `REALRUN_STOP_PATH`, `REALRUN_LOCATION_PATH`, and `REALRUN_STATUS_PATH` are worker state paths set by the desktop runner.
- Use the pinned pymobiledevice3 version from `requirements.txt`; its connection and DVT APIs are async.
- `run.py` converts route coordinates to WGS-84 and sends them to iOS.
- Runtime state lives under `.desktop_state/`:
  - `run.log`
  - `current_location.json`
  - `stop.request`
  - `status.json`
  - `runner.lock`

## Coordinates

- Route files are BD-09 source coordinates.
- iOS receives WGS-84 coordinates.
- The live map panel shows the WGS-84 coordinate that was just sent to iOS.
- The live map uses SDK markers: OpenStreetMap/Leaflet by default, optionally AMap (GCJ-02) or Baidu (BD-09). Local display conversions never alter the WGS-84 device send.
- Map assets live in `assets/map/` and are served on loopback by `util/map_server.py`. Provider keys stay outside the repo in Application Support/FakeLocation/map_settings.json.
- Do not reload the map for position updates or repeated idle previews. Poll at 200 ms, mark stale data, and preserve marker alignment when panning/zooming.

## Interface

- The GUI follows a warm, Claude-inspired style. `THEME` in `desktop_app.py` is the single palette; keep `assets/map/live_map.html` colors in step with it.
- Serif headings use `serif_font()` (Georgia, then Songti SC). Do not set fonts for those labels in the stylesheet.
- On macOS the window uses `ExpandedClientAreaHint`; the top strip calls `startSystemMove()` so the window stays draggable.
- `assets/app_icon.png` and `assets/app_icon.icns` are the app icon. The icns sizes of 64 px and below use a simplified drawing.

## Legacy Privileged Helper

The desktop app no longer uses this helper. Do not install or update it for the no-root workflow. Previously installed system files are left untouched.

- The optional helper is installed by `install_macos_privilege_helper.sh`.
- It writes:
  - `/usr/local/libexec/fake-location/privileged_runner`
  - `/etc/sudoers.d/fake-location-realrun`
- The helper must stay scoped to the current project path and the app support project path.
- If the project is moved, reinstall the helper from the new path.
- Before adding or changing system-level permissions, ask the user unless they already requested that exact action in the current turn.

## Verification

Run these checks before committing code changes. Set `PYTHONPYCACHEPREFIX` and `TMPDIR` to a unique `mktemp -d` directory, then remove it after validation:

```shell
source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate RealRun
python -m py_compile desktop_app.py desktop_runner.py run.py main.py config.py driver/*.py init/*.py util/*.py
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v
node tests/test_live_map.js
python -m pip check
zsh -n start_desktop_app.command setup_realrun_macos.sh build_desktop_app_macos.sh install_macos_privilege_helper.sh uninstall_macos_privilege_helper.sh
git diff --check
```

For packaged app changes, build with:

```shell
./build_desktop_app_macos.sh
```

Then install with:

```shell
rm -rf /Applications/FakeLocation.app
ditto dist/FakeLocation.app /Applications/FakeLocation.app
```
