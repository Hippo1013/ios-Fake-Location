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
- `desktop_runner.py` is the elevated wrapper that starts `main.py`.
- `main.py` connects to the device, starts the tunnel, sends route coordinates, and clears location on stop.
- `run.py` converts route coordinates to WGS-84 and sends them to iOS.
- Runtime state lives under `.desktop_state/`:
  - `run.log`
  - `current_location.json`
  - `stop.request`

## Coordinates

- Route files are BD-09 source coordinates.
- iOS receives WGS-84 coordinates.
- The live map panel shows the WGS-84 coordinate that was just sent to iOS.
- The map uses Apple Maps as a base layer and a local marker overlay for live movement.
- Do not reload the map for every coordinate update. Only recenter the base map when the local marker approaches the visible edge.

## Privileged Helper

- The optional helper is installed by `install_macos_privilege_helper.sh`.
- It writes:
  - `/usr/local/libexec/fake-location/privileged_runner`
  - `/etc/sudoers.d/fake-location-realrun`
- The helper must stay scoped to the current project path and the app support project path.
- If the project is moved, reinstall the helper from the new path.
- Before adding or changing system-level permissions, ask the user unless they already requested that exact action in the current turn.

## Verification

Run these checks before committing code changes:

```shell
source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate RealRun
python -m py_compile desktop_app.py desktop_runner.py run.py main.py config.py driver/connect.py driver/location.py init/init.py init/tunnel.py init/route.py util/route.py
zsh -n start_desktop_app.command setup_realrun_macos.sh build_desktop_app_macos.sh install_macos_privilege_helper.sh uninstall_macos_privilege_helper.sh
git diff --check
```

For packaged app changes, build with:

```shell
python -m PyInstaller --clean --noconfirm FakeLocation-macos.spec
```

Then install with:

```shell
rm -rf /Applications/FakeLocation.app
ditto dist/FakeLocation.app /Applications/FakeLocation.app
```
