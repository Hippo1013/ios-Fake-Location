# Fake Location

Fake Location is a desktop launcher and Python runner for iOS/iPadOS 17+ location simulation. The core virtual location flow is unchanged: the app connects to a trusted device with `pymobiledevice3`, starts the tunnel, reads the selected route, sends simulated coordinates, and clears location on stop.

This branch focuses on a native macOS workflow. Earlier desktop prototype files that are not used on macOS have been removed.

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
4. Watch logs in the app.
5. Click `停止` to request cleanup and stop the simulation.

If no iPhone or iPad is connected when the runner starts, the app keeps running and writes a waiting message to the log. Connect one unlocked trusted device and the workflow continues automatically.

The launcher updates `config.yaml` before starting `main.py`. Runtime logs are written to:

```text
.desktop_state/run.log
```

When running the packaged `.app`, runtime files are copied to a writable macOS app support directory:

```text
~/Library/Application Support/FakeLocation/project
```

That directory stores the active `config.yaml`, route files, and `.desktop_state/run.log`.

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

The helper is intentionally scoped to the current Fake Location project path and the packaged app support project path. Remove it with:

```shell
./uninstall_macos_privilege_helper.sh
```

## Build macOS App

```shell
./build_desktop_app_macos.sh
```

The app is generated at:

```text
dist/FakeLocation.app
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
