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

## Distance-based track model

The runner builds a path and a clock. The path gives a position for each
metre travelled. The clock gives the time needed to reach that metre.
At each tick [run.py](../run.py) inverts the clock and looks up the position.
This separation keeps the two random streams independent even when a lap
crosses a kilometre boundary.

![Three laps at a ZJG corner and the same three target splits under the old and new models](track-comparison.svg)

The dashed line shows the supplied polyline. The lower charts show the
speed transition at 1 km for a change from 357 to 314 seconds per kilometre.
Both curves cover the first kilometre in 357 seconds.

### Random variation at two scales

| Scale | Path | Clock |
| --- | --- | --- |
| Large | One east/north shift per lap, 1 m standard deviation per axis, radius ≤ 1.75 m | One independent target offset per scheduled split, 15 s/km standard deviation, ±30 s/km |
| Local | Sideways displacement, 1 m standard deviation, ±1.5 m | Relative speed change, 5.5% standard deviation, ±8% |
| Characteristic distance $L$ | 10 m of base path | 100 m of measured travel |

Standard deviations describe the Gaussian draws before truncation and
timing correction. For large offsets [the sampler](../util/curve.py)
rejects the entire draw outside its interval or disk. Local variations
share a distance-dependent process. The spacing $h_i$ ranges from
$0.65L$ to $1.35L$. A nearby sample retains more of its predecessor.

$$
\rho_i=e^{-h_i/L}, \qquad
z_i=\rho_i z_{i-1}+\sqrt{1-\rho_i^2}\,\varepsilon_i,
\qquad z_0,\varepsilon_i \sim \mathcal N(0,1).
$$

The initial value and innovations are independent. Mapping each Gaussian
quantile to the same quantile of the truncated distribution keeps the
specified bounds. The correlation formula applies to the latent variables
before this mapping. A shape-preserving cubic Hermite curve joins the
samples. It follows the trend through a knot and levels out at extrema.
It stays between each pair of neighbouring values.

### Path geometry

Each lap starts from the fixed WGS-84 polyline. In local east/north metres
the displacement at base distance $s$ is

$$
\Delta(s) = (1-w)B_j+wB_{j+1}
+\operatorname{proj}_{1.5}\big(C(s)+u(s)n(s)\big).
$$

- $B_j$ is the lap translation. The weight $w$ stays zero until the last
  25 m, then follows $3t^2-2t^3$ from zero to one.
- $C$ rounds the corners with cubic segments that pass through each source
  vertex and share a tangent there. Each side uses at most 6 m and at most
  half the edge length.
- $u$ is the local fluctuation along the unit normal $n$ of the rounded
  path. It reaches zero with zero slope at both ends of the lap.
- Projection onto the 1.5 m disk includes the corner correction. The
  combined displacement at a sampled point stays within 3.25 m of the
  original polyline. Consecutive laps share their shifted endpoint.

The runner samples original vertices, random anchors and a 1 m grid,
measures the resulting polyline and prepares the next lap in advance.

### Timing constraints

For a target of $D$ seconds, a relative speed fluctuation $r$ produces a
raw pace factor $1/(1+r)$. The runner adds one common bias to the interior
factors and bounds them to $[1/1.08,1/0.92]$. It selects the bias by bisection
using exact integrals of the cubic segments. For the resulting curve $f$,

$$
T(x)=\frac{D}{1000}\int_0^x f(s)\,ds, \qquad T(1000)=D.
$$

The positive pace gives a unique distance for every elapsed time.
At the boundary between targets $A$ and $B$, the shared speed
$2000/(A+B)$ m/s gives equal relative deviations in opposite directions.
Each side clips this speed to its allowed interval. When the intervals
are disjoint, their closest endpoints give the smallest possible jump.
After 3 km each new kilometre retains the third target and draws a fresh curve.

### Offline comparison

The comparison uses the same three source files as commit `6122a45`.
The turn column shows the 99th percentile of absolute heading changes at
0.6 m spacing over 36 laps per route. The distance column sums WGS-84
distances between consecutive 5 Hz positions in one 4 km playback per route
with targets of 357, 314, 319 and 319 seconds.

| Route | Turn angle, previous → current | Sampled distance, previous → current |
| --- | ---: | ---: |
| ZJG | 17.24° → 9.04° | 3997.97 → 3999.39 m |
| HN | 13.09° → 6.29° | 3998.89 → 3999.63 m |
| YQ | 11.13° → 4.88° | 3999.02 → 3999.68 m |

For 1,000 matched three-split plans, 1,961 of 2,000 boundaries previously
had a speed jump above $10^{-8}$ m/s. The revised model had nine, all with
disjoint speed intervals. The root mean square relative speed deviation
sampled every metre changed from 2.81% to 3.10%.

These checks measure simulation behaviour. They do not establish agreement
with a runner's GPS trace. The worker targets one update every 200 ms and
skips missed deadlines. The map shows the last successfully sent position
and up to 1,500 trail points. Phone measurements can differ due to sampling,
smoothing and straight-line shortcuts across bends.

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
