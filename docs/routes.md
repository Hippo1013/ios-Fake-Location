# Route files and track simulation

## Route selection

Select a route in the sidebar. The map previews its first point. The route card
shows **基准配速** for the three track routes and **速度** for ordinary routes.
Click **启动虚拟定位** to save the selection and start a new session. To switch
routes during a run, click **停止**, wait for cleanup, then start the new route.

| Sidebar | File | Zhejiang University field | Points | Base lap |
| --- | --- | --- | ---: | ---: |
| ZJG | [ZJG_route.txt](../ZJG_route.txt) | 紫金港校区西田径场 | 25 | 459.02 m |
| HN | [HN_route.txt](../HN_route.txt) | 海宁国际校区综合体育馆东侧田径场 | 46 | 433.21 m |
| YQ | [YQ_route.txt](../YQ_route.txt) | 玉泉校区田径场 | 48 | 430.83 m |

Each length sums the WGS-84 geodesic distances between consecutive points,
including the closing segment. These figures describe the supplied polylines.
The field's nominal lane length and the length of each simulated lap can differ.

## Pace and distance

| Cumulative distance | Baseline | Session target range |
| --- | --- | --- |
| 0–1 km | 5:43/km | 5:13–6:13/km |
| 1–2 km | 5:35/km | 5:05–6:05/km |
| 2–3 km | 5:29/km | 4:59–5:59/km |
| After 3 km | Third session target | Same target, fresh speed profile |

Each start draws three independent pace offsets in seconds per kilometre.
The runner rejects samples outside ±30 seconds, rounds to whole seconds
and logs the resulting targets under **本次目标配速**. Later kilometres
can be slower or faster than earlier ones. Distance starts at zero and
continues across laps until stopped.

[util/route.py](../util/route.py) defines the exact filenames in `TRACK_ROUTES`
and the baseline durations in `TRACK_PACE_SECONDS`. Both the desktop card and
[main.py](../main.py) use the same filename check. Renaming a track file to a
different basename selects the ordinary route behaviour. Ordinary routes use
`v` in metres per second as their nominal speed, with per-lap variation.
The worker accepts a finite value strictly between 0 and 60. Track routes
ignore `v`.

## Track generation

[run.py](../run.py) uses separate random generators for path and speed.
Each launch draws fresh samples. The source file stays fixed across laps.

| Component | Interval | Gaussian standard deviation before truncation | Limit |
| --- | --- | --- | --- |
| Session pace | First three kilometres, once per session | 15 s/km | ±30 s/km |
| Lap translation | Once per lap | 1.0 m per axis | 1.75 m vector length |
| Local radial displacement | 6.5–13.5 m along the base loop | 1.0 m | ±1.5 m |
| Speed variation | 65–135 m of cumulative travel | 5.5% of target speed | ±8% |

**Geometry.** Each lap starts from the fixed WGS-84 loop. The runner draws
east and north components together and rejects the entire vector if its
length exceeds 1.75 m. Over the final 25 m a cubic smoothstep blends this
translation into the next one. Adjacent laps share a shifted endpoint,
which can differ on each pass. The idle preview shows the original point.

Local radial offsets use the centre of the base loop's bounding box.
They fade to zero at each lap boundary. The runner combines both offsets
in metres before moving each point. The combined displacement can reach
3.25 m. It samples the smoothstep curve at original vertices, random
anchors and every 2 m. Each displaced lap is measured separately and
the next lap is prepared in advance.

**Timing.** The runner chooses new irregular anchor positions for each
kilometre. Both endpoints use the kilometre's target speed. The runner
converts speeds to seconds per metre and weights each interior sample by
the lengths of both adjoining intervals. It centres and bounds these
values and interpolates them linearly over distance. The resulting segment
times sum to the sampled target. Inverting this integral gives distance
at each scheduled update.

**Display.** The runner targets one update every 200 ms and skips missed
deadlines. The desktop map shows the last successfully sent position and up
to 1,500 trail points, about five minutes at 5 Hz. Nearby laps can overlap at
the full-field zoom level. A phone app can report different distances or
splits due to sampling, smoothing and straight-line shortcuts across bends.

## Route files and deployment

Use the active project directory for your launch method.

| Launch method | Active directory |
| --- | --- |
| `start_desktop_app.command` or `python desktop_app.py` | Repository root |
| `python main.py` | Working directory containing `config.yaml` |
| Packaged macOS app | `~/Library/Application Support/FakeLocation/project` |

Place a UTF-8 file named `*_route.txt` in that directory and reopen the
launcher to refresh the sidebar. Use at least two distinct BD-09 points.
[The parser](../util/route.py) expects comma-separated objects with `lng` and
`lat` and supplies the outer array brackets itself. The runner closes the loop
automatically. This example uses the first two points of YQ.

```text
{"lng":"120.13110652","lat":"30.26937993"},
{"lng":"120.13113918","lat":"30.26945571"}
```

The [build specification](../FakeLocation-macos.spec) includes all matching
route files at the repository root. At launch, the packaged app refreshes
worker code and assets from its bundle. It only copies missing route files
and a missing configuration. To update an existing route, compare the active
copy with the repository version and apply the intended changes to the active
copy. Rebuilding alone leaves existing user routes in place.

## Verification and troubleshooting

- **Missing sidebar entry.** Check the active directory, filename suffix and
  whether the launcher was restarted after adding the file.
- **Unexpected speed or pace.** Check the exact basename, the card and the
  route line in `.desktop_state/run.log`. A sidebar change takes effect when
  starting a new session. The CLI reads `routeConfig` from `config.yaml`.
- **Unexpected geometry.** Check for BD-09 input, longitude/latitude order
  and an older same-name file in Application Support. An idle marker shows
  only the first point.
- **Regression checks.** Follow [Validation](../README.md#validation).
  [Runtime tests](../tests/test_runtime.py) exercise route selection, speed
  bounds, irregular anchors, 100 m marks, timing through 4 km, translation,
  local offsets and continuous lap transitions. Use a connected device to check actual position delivery
  and restoration.
