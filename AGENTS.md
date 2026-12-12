# Agent Guide

This project is the Windows desktop branch of Fake Location. Keep changes focused on the Windows workflow unless the user explicitly asks for cross-platform work.

## Environment

- Work in the `RealRun` conda environment.
- Prefer `requirements.txt` as the single dependency source.
- Use Python 3.11.
- The app is PySide6 based and packaged with `FakeLocation.spec`.
- Keep the Windows launcher and worker unprivileged.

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

## Route maintenance

- Keep the GUI and worker on the same `util/route.py` filename check and split schedule. A new `*_route.txt` is an ordinary route unless explicitly registered in `TRACK_ROUTES`.
- In `run.py`, derive every lap from the fixed WGS-84 base. Keep the common start and measure each displaced lap. Kilometre timing spans lap boundaries and continues at the last target until stopped.
- Keep path and speed randomness independent. Use fixed seeds only in tests. Check both 100 m anchors and total split duration when changing pace interpolation.
- The packaged launcher refreshes worker files at startup but preserves existing route files and configuration. Compare the active %LOCALAPPDATA% copy before diagnosing stale routes.
- [Route guide](docs/routes.md) covers file format, timing, geometry and deployment.

## Coordinates

- Route files are BD-09 source coordinates.
- iOS receives WGS-84 coordinates.
- The live map panel shows the WGS-84 coordinate that was just sent to iOS.
- The live map uses SDK markers: OpenStreetMap/Leaflet by default, optionally AMap (GCJ-02) or Baidu (BD-09). Local display conversions never alter the WGS-84 device send.
- Map assets live in `assets/map/` and are served on loopback by `util/map_server.py`. Provider keys stay outside the repo in %LOCALAPPDATA%/FakeLocation/map_settings.json.
- Do not reload the map for position updates or repeated idle previews. Poll at 200 ms, mark stale data, and preserve marker alignment when panning/zooming.

## Interface

- The GUI follows a warm, Claude-inspired style. `THEME` in `desktop_app.py` is the single palette; keep `assets/map/live_map.html` colors in step with it.
- Serif headings use `serif_font()` (Georgia, then SimSun). Do not set fonts for those labels in the stylesheet.
- On Windows the window uses `ExpandedClientAreaHint`; the top strip calls `startSystemMove()` so the window stays draggable.
- `assets/app_icon.png` and `assets/app_icon.ico` are the app icon. The ico sizes of 64 px and below use a simplified drawing.

## Verification

Use the Python and map checks in [Validation](README.md#validation), run `git diff --check` and build with `build_desktop_app.cmd` on Windows. Use a unique system temporary directory for test outputs, caches and scratch files and remove it afterwards. Verify device location and restoration separately.
