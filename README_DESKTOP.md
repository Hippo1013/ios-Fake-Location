# Desktop Launcher

This launcher is the source-run desktop UI for the RealRun workflow on Windows.

## Start

Double-click:

```text
start_desktop_app.cmd
```

The script activates the `RealRun` conda environment and starts `desktop_app.py`.

## Use

1. Select a route from the destination list.
2. Click `启动虚拟定位`.
3. Accept the Windows UAC prompt.
4. Watch logs in the app.
5. Click `停止` to request cleanup and stop the location simulation.

The app updates `config.yaml` before launching `main.py`. The elevated runner writes logs to `.desktop_state/run.log`.

## Notes

- Windows is required.
- The connected iPhone or iPad must be unlocked and trusted.
- Do not close the elevated runner window directly while simulation is active; use the app's stop button first.

## Build App

Run:

```text
build_desktop_app.cmd
```

The Windows app is generated at:

```text
dist\FakeLocation\FakeLocation.exe
```
