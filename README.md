<p align="center">
  <img src="assets/app_icon.png" width="132" alt="Fake Location app icon">
</p>

<h1 align="center">Fake Location</h1>

<p align="center">
  选一条路线，让 iPhone 沿着它走。<br>
  A calm Windows desktop app for route-based iOS location simulation.
</p>

<p align="center">
  <img alt="Windows desktop" src="https://img.shields.io/badge/Windows-desktop-1f1e1b?style=flat-square&logo=windows&logoColor=white">
  <img alt="Python 3.11" src="https://img.shields.io/badge/Python-3.11-d97757?style=flat-square">
  <img alt="PySide6" src="https://img.shields.io/badge/PySide6-Qt%206-5e5c55?style=flat-square">
  <img alt="iOS USB and RSD" src="https://img.shields.io/badge/iOS-USB%20%2F%20RSD-c6613f?style=flat-square">
  <img alt="MPL-2.0 license" src="https://img.shields.io/badge/license-MPL--2.0-99968c?style=flat-square">
</p>

<p align="center">
  <img src="docs/screenshot.png" width="900" alt="macOS design reference for the Fake Location window with the route sidebar, current route card, live map and activity log">
</p>

Fake Location is a desktop launcher and Python runner for iOS/iPadOS location simulation. The app connects to a trusted device with `pymobiledevice3 11.20.2`, automatically selects classic USB or a no-root RSD tunnel, prepares its Developer Disk Image, and sends simulated coordinates through the appropriate async location service. Stopping clears simulated location before closing the connection.

## Interface

The desktop app borrows the calm look of Claude's web app: a warm ivory canvas, a terracotta accent, and serif headings set in Georgia and SimSun.

- **Sidebar**: every `*_route.txt` route in one list, with the connection mode in the footer.
- **Current route card**: route name, file, speed or kilometre pace, config file, and coordinate systems, with **停止** and **启动虚拟定位** beside the live status.
- **Panels**: the live map and the activity log sit side by side and can be resized.
- **Window**: the background runs under the transparent Windows title bar. The top strip still drags the window, and a double-click maximizes or restores it.
- **Icon**: a terracotta squircle with topographic contours, a dotted route, and a cream pin with pulse rings. Sizes of 64 px and below use a simplified drawing.

## Requirements

- 64-bit Windows with Miniconda or Anaconda and Apple Devices or iTunes with a working Apple Mobile Device Service
- One connected iPhone or iPad
- An iOS/iPadOS version with a compatible developer image and location service (see compatibility below)
- Device unlocked and trusted by this computer
- Developer Mode enabled on iOS/iPadOS 16 or newer; older versions have no such switch
- Internet access for the first developer image download and device personalization

Only connect one iPhone or iPad at a time.

## Windows Setup

In Anaconda Prompt, create or update the `RealRun` conda environment:

```shell
setup_realrun_windows.cmd
```

The script creates `RealRun` with Python 3.11 if needed and installs the packages in `requirements.txt`. The packaged app also uses this environment for its worker.

## Windows Start

Open **FakeLocation.exe** from the unpacked build folder or double-click `start_desktop_app.cmd` in the checkout. From a terminal in the repository root, you can also run the launcher directly.

```shell
conda activate RealRun
python desktop_app.py
```

## Use

1. Select a route in the sidebar. The idle map previews the first point. The card shows the baseline kilometre splits for [track routes](#routes-and-config) and the nominal speed for other routes.
2. Click `启动虚拟定位`.
3. Wait for connection and developer image preparation. No administrator prompt is needed.
4. Watch the live virtual coordinate in the **实时位置** map panel and review the **运行日志** panel.
5. Click `停止` to request cleanup and stop the simulation.

If no iPhone or iPad is connected when the runner starts, the app keeps running and writes a waiting message to the log. Connect one unlocked trusted device and the workflow continues automatically.

Starting a session saves the selected filename to `routeConfig` in the active `config.yaml`. Source launches use the checkout. The packaged app uses `%LOCALAPPDATA%/FakeLocation/project` and preserves existing routes and configuration across launches.

The desktop runner writes the log to `.desktop_state/run.log` and the last successfully sent WGS-84 coordinate to `.desktop_state/current_location.json` under the active directory.

The map loads once. Position updates move the map SDK marker, without reloading the page. The UI polls every 200 ms; a 160 ms transition smooths movement between successfully sent points without predicting future positions. Dragging disables automatic following; use the follow button to resume. Recent trail history is capped at 1,500 points. Preview, last-sent coordinates, and delayed updates are explicitly labelled.

Use **地图设置** to select OpenStreetMap (no key), AMap JSAPI 2.0 (browser Key and securityJsCode), or Baidu JSAPI 4.0 (browser AK). Allow `127.0.0.1` in the provider's domain/Referer whitelist. Bundled assets are served only on a random loopback port. Keys are saved locally in `%LOCALAPPDATA%/FakeLocation/map_settings.json`, outside the repository and app bundle. Map providers receive ordinary map requests; no phone-screen capture is performed.

The WGS-84 coordinate sent to iOS remains unchanged. Display coordinates are converted locally to GCJ-02 for AMap and BD-09 for Baidu. These conventional local transforms are approximate; they do not guarantee pixel-identical agreement with the phone app's own processing. OpenStreetMap uses WGS-84 directly. SDK markers follow the actual map projection at every zoom level. Provider loading requires network access and valid keys; without keys only the OpenStreetMap path can be exercised end to end.

OpenStreetMap tile requests retain attribution and browser caching and identify the app. There is no bulk/offline tile download. Leaflet 1.9.4 and its BSD license are bundled in `assets/map/`.

## Developer Mode and New iPhones

On iOS/iPadOS 16 or newer, enable **Settings → Privacy & Security → Developer Mode** on the iPhone, restart it when prompted, unlock it, and confirm **Turn On**. If the switch is absent, connect and trust this PC, then reveal it from `RealRun`:

```shell
python -m pymobiledevice3 amfi reveal-developer-mode
```

This only reveals the switch. Enabling Developer Mode and confirming the restart remain manual steps.

For iOS 27 and newer, developer images are prepared as Cryptex1 over RSD. iOS 17–26 use the personalized-image flow; iOS 16 and earlier use classic version-matched developer images. Existing images are reused. An image download or personalization error stops startup and appears in the log; the app does not uninstall existing images or reset device settings to recover.

`requirements.txt` is the dependency source. Run `setup_realrun_windows.cmd` when upgrading the app. The packaged launcher selects `RealRun` explicitly and refuses a mismatched communication-library version.

## Compatibility

The connection path is selected automatically; the app no longer rejects systems older than iOS 17. A working Apple developer service and a compatible image are still required, so this is not a guarantee for every historical device or future iOS release.

| iOS / iPadOS | Connection and location service | Developer image | Verification |
| --- | --- | --- | --- |
| 15 and earlier | Classic USB / `com.apple.dt.simulatelocation`; no Developer Mode check | Matching classic DDI | Automated routing and protocol tests; no old-device test yet |
| 16.x | Classic USB / `com.apple.dt.simulatelocation`; Developer Mode required | Matching classic DDI | Automated routing and protocol tests; no old-device test yet |
| 17.0–17.3.x | USB identification and Bonjour RemotePairing on the same Wi-Fi network / DVT | Personalized DDI | Automated routing tests; no device test yet |
| 17.4–26.x | In-process USB userspace RSD / DVT | Personalized DDI | Automated routing tests; no device test yet |
| 27.x | In-process USB userspace RSD / DVT | Cryptex1 DDI | Automated routing tests only on this branch |

Classic images are taken from the configured image directory or downloaded from the upstream image repository. If a historical version has no downloadable image, put a matching `DeveloperDiskImage.dmg` and `DeveloperDiskImage.dmg.signature` in the configured `imageDir`, optionally under a `major.minor` subdirectory (for example `DeveloperDiskImage/12.5/`). Absolute `imageDir` paths also work. In the packaged app, relative paths resolve against the active LocalAppData project directory. Images are never substituted across OS versions to force a mount.

Upstream references: [location and image commands](https://doronz88.github.io/pymobiledevice3/guides/cli-recipes/), [RSD transport support](https://doronz88.github.io/pymobiledevice3/guides/ios17-tunnels/).

## Stopping and Failures

Click **停止** and wait for cleanup before closing the window. `Ctrl+C` also requests cleanup in CLI mode. The map reports coordinates successfully sent to iOS, not independent GPS readback. Check the phone's map to verify the visible result.

If USB disconnects or cleanup fails, the app reports that restoration could not be confirmed. Reconnect and retry; reboot the phone if the simulated location persists. Developer Mode and the developer image are not removed on stop; the app closes its own DVT and tunnel sessions.

## Windows build

Run `build_desktop_app.cmd` after setup. Keep the entire `dist/FakeLocation` directory together, including `_internal`. Launch `FakeLocation.exe` after installing RealRun on the target PC. If the environment lives in a custom directory, activate it in Anaconda Prompt and launch the executable from there.

The first packaged launch initializes `%LOCALAPPDATA%/FakeLocation/project`. To keep customized routes from older Windows builds, copy your own route files and configuration from the old working directory while the app is closed. Leave the new Python files and bundled assets in place.

## Command Line

The desktop launcher is recommended on Windows. To run the core flow directly:

```shell
conda activate RealRun
python main.py
```

Stop with `Ctrl+C` so the cleanup step can clear the simulated location.

## Routes and Config

Choose **ZJG** (紫金港西田径场), **HN** (海宁国际校区田径场) or **YQ** (玉泉田径场) for track simulation. Each run draws independent offsets of up to ±30 s/km around **5:43, 5:35 and 5:29/km**. The log shows the session targets. After 3 km the runner keeps that session's third target. Each lap translates by up to 1.75 m and blends into the next over its last 25 m. Lateral motion (up to 1.5 m including corner rounding) and speed variation (±8%) use the same [distance-based model](docs/routes.md#distance-based-track-model).

Other routes use `v` in `config.yaml` as the nominal speed in m/s. The CLI uses the filename in `routeConfig`. Set `imageDir` to supply local classic developer images for iOS 16 and earlier.

The [route guide](docs/routes.md) covers BD-09 file format, measured loop lengths, pace calibration, random offsets and packaged route updates.

## Validation

Run these checks from the repository root in `RealRun`. The map checks also require Node.js.

```shell
python -B -m unittest discover -s tests -v
node tests/test_live_map.js
python -m pip check
```

Tests cover version-based backend selection, legacy Developer Mode handling and wire protocol, local image pairs, cancelled startup, failed sends, stale image state, device selection, route-coordinate publication, track pacing and geometry, map updates, and cleanup. They do not replace real-device verification.

The worker uses `REALRUN_STOP_PATH`, `REALRUN_LOCATION_PATH`, and `REALRUN_STATUS_PATH` for its stop request, last successfully sent coordinate, and phase/error state. The desktop runner sets them automatically under `.desktop_state/`; `runner.lock` prevents duplicate workers in the same runtime directory.
