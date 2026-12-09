<p align="center">
  <img src="assets/app_icon.png" width="132" alt="Fake Location app icon">
</p>

<h1 align="center">Fake Location</h1>

<p align="center">
  选一条路线，让 iPhone 沿着它走。<br>
  A calm macOS desktop app for route-based iOS location simulation.
</p>

<p align="center">
  <img alt="macOS desktop" src="https://img.shields.io/badge/macOS-desktop-1f1e1b?style=flat-square&logo=apple&logoColor=white">
  <img alt="Python 3.11" src="https://img.shields.io/badge/Python-3.11-d97757?style=flat-square">
  <img alt="PySide6" src="https://img.shields.io/badge/PySide6-Qt%206-5e5c55?style=flat-square">
  <img alt="iOS USB and RSD" src="https://img.shields.io/badge/iOS-USB%20%2F%20RSD-c6613f?style=flat-square">
  <img alt="MPL-2.0 license" src="https://img.shields.io/badge/license-MPL--2.0-99968c?style=flat-square">
</p>

<p align="center">
  <img src="docs/screenshot.png" width="900" alt="Fake Location window with the route sidebar, current route card, live map and activity log">
</p>

Fake Location is a desktop launcher and Python runner for iOS/iPadOS location simulation. The app connects to a trusted device with `pymobiledevice3 11.20.2`, automatically selects classic USB or a no-root RSD tunnel, prepares its Developer Disk Image, and sends simulated coordinates through the appropriate async location service. Stopping clears simulated location before closing the connection.

This branch focuses on a native macOS workflow. Earlier desktop prototype files that are not used on macOS have been removed.

## Interface

The desktop app borrows the calm look of Claude's web app: a warm ivory canvas, a terracotta accent, and serif headings set in Georgia and Songti.

- **Sidebar**: every `*_route.txt` route in one list, with the connection mode in the footer.
- **Current route card**: route name, file, speed or lap pace, config file, and coordinate systems, with **停止** and **启动虚拟定位** beside the live status.
- **Panels**: the live map and the activity log sit side by side and can be resized.
- **Window**: the background runs under the transparent macOS title bar. The top strip still drags the window, and a double-click maximizes or restores it.
- **Icon**: a terracotta squircle with topographic contours, a dotted route, and a cream pin with pulse rings. Sizes of 64 px and below use a simplified drawing.

## Features

- Native macOS desktop launcher built with PySide6.
- `RealRun` conda environment setup script.
- Warm, Claude-inspired interface with a route sidebar, status chip, and side-by-side map and log panels.
- Route selection and `config.yaml` update from the GUI.
- Waits for an unlocked trusted iPhone or iPad instead of exiting when no device is connected.
- USB startup without administrator permission.
- Automatic classic USB support for iOS 16 and earlier, and RSD/DVT support for iOS 17+.
- Automatic developer image preparation, including Cryptex1 for iOS 27 / iPhone 18.
- Explicit startup, image preparation, simulation, cleanup, and failure states.
- Live map with OpenStreetMap, AMap (高德), and Baidu (百度) providers.
- Native map markers, 5 Hz coordinate updates, short movement transitions, and a bounded recent trail. Panning and zooming keep the marker attached to its geographic position.
- Runtime logs and live coordinate state under `.desktop_state/`.

## Requirements

- macOS with Miniconda or Anaconda
- One connected iPhone or iPad
- An iOS/iPadOS version with a compatible developer image and location service (see compatibility below)
- Device unlocked and trusted by this computer
- Developer Mode enabled on iOS/iPadOS 16 or newer; older versions have no such switch
- Internet access for the first developer image download and device personalization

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

1. Select a route in the sidebar.
2. Click `启动虚拟定位`.
3. Wait for connection and developer image preparation. No administrator prompt is needed.
4. Watch the live virtual coordinate in the **实时位置** map panel and review the **运行日志** panel.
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

The map loads once. Position updates move the map SDK marker, without reloading the page. The UI polls every 200 ms; a 160 ms transition smooths movement between successfully sent points without predicting future positions. Dragging disables automatic following; use the follow button to resume. Recent trail history is capped at 1,500 points. Preview, last-sent coordinates, and delayed updates are explicitly labelled.

Use **地图设置** to select OpenStreetMap (no key), AMap JSAPI 2.0 (browser Key and securityJsCode), or Baidu JSAPI 4.0 (browser AK). Allow `127.0.0.1` in the provider's domain/Referer whitelist. Bundled assets are served only on a random loopback port. Keys are saved locally in `~/Library/Application Support/FakeLocation/map_settings.json`, outside the repository and app bundle. Map providers receive ordinary map requests; no phone-screen capture is performed.

The WGS-84 coordinate sent to iOS remains unchanged. Display coordinates are converted locally to GCJ-02 for AMap and BD-09 for Baidu. These conventional local transforms are approximate; they do not guarantee pixel-identical agreement with the phone app's own processing. OpenStreetMap uses WGS-84 directly. SDK markers follow the actual map projection at every zoom level. Provider loading requires network access and valid keys; without keys only the OpenStreetMap path can be exercised end to end.

OpenStreetMap tile requests retain attribution and browser caching and identify the app. There is no bulk/offline tile download. Leaflet 1.9.4 and its BSD license are bundled in `assets/map/`.

When running the packaged `.app`, runtime files are copied to a writable macOS app support directory:

```text
~/Library/Application Support/FakeLocation/project
```

That directory stores the active `config.yaml`, route files, runtime logs, and live location state.

If the location does not restore after an abnormal exit, reboot the iPhone or iPad.

## Developer Mode and New iPhones

On iOS/iPadOS 16 or newer, enable **Settings → Privacy & Security → Developer Mode** on the iPhone, restart it when prompted, unlock it, and confirm **Turn On**. If the switch is absent, connect and trust this Mac, then reveal it from `RealRun`:

```shell
python -m pymobiledevice3 amfi reveal-developer-mode
```

This only reveals the switch. Enabling Developer Mode and confirming the restart remain manual steps.

For iOS 27 and newer, developer images are prepared as Cryptex1 over RSD. iOS 17–26 use the personalized-image flow; iOS 16 and earlier use classic version-matched developer images. Existing images are reused. An image download or personalization error stops startup and appears in the log; the app does not uninstall existing images or reset device settings to recover.

`requirements.txt` is the dependency source. Run `./setup_realrun_macos.sh` when upgrading the app. The packaged launcher selects `RealRun` explicitly and refuses a mismatched communication-library version.

## Compatibility

The connection path is selected automatically; the app no longer rejects systems older than iOS 17. A working Apple developer service and a compatible image are still required, so this is not a guarantee for every historical device or future iOS release.

| iOS / iPadOS | Connection and location service | Developer image | Verification |
| --- | --- | --- | --- |
| 15 and earlier | Classic USB / `com.apple.dt.simulatelocation`; no Developer Mode check | Matching classic DDI | Automated routing and protocol tests; no old-device test yet |
| 16.x | Classic USB / `com.apple.dt.simulatelocation`; Developer Mode required | Matching classic DDI | Automated routing and protocol tests; no old-device test yet |
| 17.0–17.3.x | Upstream macOS native RSD fallback / DVT | Personalized DDI | Automated routing tests; no device test yet |
| 17.4–26.x | In-process USB userspace RSD / DVT | Personalized DDI | Automated routing tests; no device test yet |
| 27.x | In-process USB userspace RSD / DVT | Cryptex1 DDI | iPhone 18 Pro / iOS 27.0.1: location change and restoration confirmed on 2026-10-03 |

Classic images are taken from the local Xcode installation or downloaded from the upstream image repository. If a historical version has no downloadable image, put a matching `DeveloperDiskImage.dmg` and `DeveloperDiskImage.dmg.signature` in the configured `imageDir`, optionally under a `major.minor` subdirectory (for example `DeveloperDiskImage/12.5/`). Absolute `imageDir` paths also work. In the packaged app, relative paths resolve against the active Application Support project directory. Images are never substituted across OS versions to force a mount.

Upstream references: [location and image commands](https://doronz88.github.io/pymobiledevice3/guides/cli-recipes/), [RSD transport support](https://doronz88.github.io/pymobiledevice3/guides/ios17-tunnels/).

## Stopping and Failures

Click **停止** and wait for cleanup before closing the window. `Ctrl+C` and `SIGTERM` also request cleanup in CLI mode. The map reports coordinates successfully sent to iOS, not independent GPS readback. Check the phone's map to verify the visible result.

If USB disconnects or cleanup fails, the app reports that restoration could not be confirmed. Reconnect and retry; reboot the phone if the simulated location persists. Developer Mode and the developer image are not removed on stop; the app closes its own DVT and tunnel sessions.

Older installations may still have the optional privileged helper. This version does not call it or change its system permissions. Its uninstall script remains available for manual removal.

## Build macOS App

```shell
./build_desktop_app_macos.sh
```

The build uses a temporary system directory for intermediate files and cleans it on exit. The app is generated at:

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
python main.py
```

Stop with `Ctrl+C` so the cleanup step can clear the simulated location.

## Routes and Config

- `config.yaml` stores speed and selected route.
- Route files use the `*_route.txt` pattern.
- The desktop launcher automatically updates `routeConfig` in `config.yaml`.
- Route files are BD-09 source coordinates. The runner converts them to WGS-84 before sending coordinates to iOS.
- `ZJG`, `HN`, and `YQ` lap routes average 5:43, 5:35, and 5:29 per kilometre for the first three kilometres. They continue averaging 5:29/km until stopped. The runner samples speed every 100 metres and varies it smoothly within ±8% of the target while preserving each kilometre's duration. Other routes use the configured `v`.
- For those three routes, the runner prepares the next lap in advance. It samples radial offsets every 10 metres of the original route, limits them to ±1.5 metres, and joins laps at the original start. Pacing uses the resulting lap lengths.
- `imageDir` optionally supplies local classic developer images for iOS 16 and earlier.

## Validation

Run runtime regression tests in `RealRun`:

```shell
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v
python -m pip check
```

Tests cover version-based backend selection, legacy Developer Mode handling and wire protocol, local image pairs, cancelled startup, failed sends, stale image state, device selection, route-coordinate publication, and cleanup. They do not replace real-device verification.

The worker uses `REALRUN_STOP_PATH`, `REALRUN_LOCATION_PATH`, and `REALRUN_STATUS_PATH` for its stop request, last successfully sent coordinate, and phase/error state. The desktop runner sets them automatically under `.desktop_state/`; `runner.lock` prevents duplicate workers in the same runtime directory.
