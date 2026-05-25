# Fake Location for macOS

Fake Location is a desktop launcher and Python runner for iOS/iPadOS 17+ location simulation. The core virtual location flow is unchanged: the app connects to a trusted device with `pymobiledevice3`, starts the tunnel, reads the selected route, sends simulated coordinates, and clears location on stop.

This branch focuses on a native macOS workflow. Earlier desktop prototype files that are not used on macOS have been removed.

## Features

- Native macOS desktop launcher built with PySide6.
- `RealRun` conda environment setup script.
- Route selection and `config.yaml` update from the GUI.
- Waits for an unlocked trusted iPhone or iPad instead of exiting when no device is connected.
- Optional passwordless helper for repeated starts without retyping the administrator password.
- Live `实时位置` panel backed by Apple Maps.
- Local marker overlay for live movement, so most coordinate updates do not reload the map.
- Runtime logs and live coordinate state under `.desktop_state/`.

## Requirements

- macOS with Miniconda or Anaconda
- One connected iPhone or iPad
- iOS or iPadOS 17 or newer
- Device unlocked and trusted by this computer
- Developer Mode enabled on the device
- Administrator permission when starting simulation

Only connect one iPhone or iPad at a time.

## macOS Setup

Create or update the `RealRun` conda environment:

```shell
./setup_realrun_macos.sh
```

The script creates `RealRun` with Python 3.11 if needed, activates it, and installs:

```shell
python -m pip install -r requirements.txt
```

If you run the packaged app from `/Applications`, the app copies its runtime project files to:

```text
~/Library/Application Support/FakeLocation/project
```

## macOS Start

Double-click:

```text
start_desktop_app.command
```

Or run from Terminal:

```shell
conda activate RealRun
python desktop_app.py
```

## Use

1. Select a route from the destination list.
2. Click `启动虚拟定位`.
3. Approve the macOS administrator prompt, unless the optional passwordless helper is installed.
4. Watch the live virtual coordinate on the Apple Maps panel and review logs in the app.
5. Click `停止` to request cleanup and stop the simulation.

If no iPhone or iPad is connected when the runner starts, the app keeps running and writes a waiting message to the log. Connect one unlocked trusted device and the workflow continues automatically.

The launcher updates `config.yaml` before starting `main.py`. Runtime logs are written to:

```text
.desktop_state/run.log
```

The live coordinate shown in `实时位置` is the WGS-84 coordinate that the runner just sent to iOS. It is written to:

```text
.desktop_state/current_location.json
```

The map is intentionally not reloaded for every coordinate update. The Apple Maps page is used as the base map, while the current virtual coordinate is shown with a local marker overlay. The base map only recenters when the marker approaches the visible edge.

When running the packaged `.app`, runtime files are copied to a writable macOS app support directory:

```text
~/Library/Application Support/FakeLocation/project
```

That directory stores the active `config.yaml`, route files, runtime logs, and live location state.

If the location does not restore after an abnormal exit, reboot the iPhone or iPad.

## Optional Passwordless Start

By default, macOS asks for an administrator password each time the simulation starts because the tunnel needs root privileges. To avoid repeated prompts, install the narrow passwordless helper once:

```shell
./install_macos_privilege_helper.sh
```

This asks for an administrator password during installation, then creates:

```text
/usr/local/libexec/fake-location/privileged_runner
/etc/sudoers.d/fake-location-realrun
```

After that, the desktop app first tries passwordless `sudo -n` through this helper. If the helper is missing or not allowed, it falls back to the normal macOS administrator prompt.

If you move the project folder, run the install script again from the new path so the helper records the updated project location.

The helper is intentionally scoped to the current Fake Location project path and the packaged app support project path. Remove it with:

```shell
./uninstall_macos_privilege_helper.sh
```

Security note: the helper grants passwordless root execution for the installed wrapper only. Keep this project directory and the app support copy writable only by trusted users, because the runner is Python code. Remove the helper if you do not want that local privilege shortcut.

## Build macOS App

```shell
./build_desktop_app_macos.sh
```

The app is generated at:

```text
dist/FakeLocation.app
```

To install the built app into Applications:

```shell
rm -rf /Applications/FakeLocation.app
ditto dist/FakeLocation.app /Applications/FakeLocation.app
```

## Command Line

The desktop launcher is recommended on macOS. To run the core flow directly:

```shell
conda activate RealRun
sudo python main.py
```

Stop with `Ctrl+C` so the cleanup step can clear the simulated location.

## Routes and Config

- `config.yaml` stores speed and selected route.
- Route files use the `*_route.txt` pattern.
- The desktop launcher automatically updates `routeConfig` in `config.yaml`.
- Route files are BD-09 source coordinates. The runner converts them to WGS-84 before sending coordinates to iOS.
