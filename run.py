"""
run.py
automatically run the route
"""

"""修正坐标误差，百度取点使用 BD-09 坐标系，iOS使用 WGS-84 坐标系，进行转换"""
import asyncio
import math
import os
import json
import time
import random
from bisect import bisect_right
from itertools import accumulate, pairwise
from pathlib import Path

from geographiclib.geodesic import Geodesic
from geopy.distance import geodesic

from driver import location
from util.route import TRACK_PACE_LIMIT, TRACK_PACE_SECONDS, TRACK_PACE_STDDEV, track_pace_label


def write_current_location(position: dict) -> None:
    location_path = os.environ.get("REALRUN_LOCATION_PATH")
    if not location_path:
        return

    payload = {
        "lat": position["lat"],
        "lng": position["lng"],
        "source": "simulated",
        "timestamp": time.time(),
    }
    path = Path(location_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp_path.replace(path)

def bd09Towgs84(position):
    wgs_p = {}

    x_pi = 3.14159265358979324 * 3000.0 / 180.0
    pi = 3.141592653589793238462643383  # π
    a = 6378245.0  # 长半轴
    ee = 0.00669342162296594323  # 偏心率平方

    def transform_lat(x, y):
        ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
        ret += (20.0 * math.sin(6.0 * x * pi) + 20.0 * math.sin(2.0 * x * pi)) * 2.0 / 3.0
        ret += (20.0 * math.sin(y * pi) + 40.0 * math.sin(y / 3.0 * pi)) * 2.0 / 3.0
        ret += (160.0 * math.sin(y / 12.0 * pi) + 320 * math.sin(y * pi / 30.0)) * 2.0 / 3.0
        return ret

    def transform_lon(x, y):
        ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
        ret += (20.0 * math.sin(6.0 * x * pi) + 20.0 * math.sin(2.0 * x * pi)) * 2.0 / 3.0
        ret += (20.0 * math.sin(x * pi) + 40.0 * math.sin(x / 3.0 * pi)) * 2.0 / 3.0
        ret += (150.0 * math.sin(x / 12.0 * pi) + 300.0 * math.sin(x / 30.0 * pi)) * 2.0 / 3.0
        return ret

    x = position['lng'] - 0.0065
    y = position['lat'] - 0.006
    z = math.sqrt(x * x + y * y) - 0.00002 * math.sin(y * x_pi)
    theta = math.atan2(y, x) - 0.000003 * math.cos(x * x_pi)

    gcj_lng = z * math.cos(theta)
    gcj_lat = z * math.sin(theta)

    d_lat = transform_lat(gcj_lng - 105.0, gcj_lat - 35.0)
    d_lng = transform_lon(gcj_lng - 105.0, gcj_lat - 35.0)

    rad_lat = gcj_lat / 180.0 * pi
    magic = math.sin(rad_lat)
    magic = 1 - ee * magic * magic
    sqrt_magic = math.sqrt(magic)

    d_lng = (d_lng * 180.0) / (a / sqrt_magic * math.cos(rad_lat) * pi)
    d_lat = (d_lat * 180.0) / (a * (1 - ee) / (magic * sqrt_magic) * pi)

    wgs_p["lat"] = gcj_lat * 2 - gcj_lat - d_lat
    wgs_p["lng"] = gcj_lng * 2 - gcj_lng - d_lng
    return wgs_p

# get the ditance according to the latitude and longitude
def geodistance(p1, p2):
    return geodesic((p1["lat"],p1["lng"]),(p2["lat"],p2["lng"])).m

def smooth(start, end, i):
    import math
    i = (i-start)/(end-start)*math.pi
    return math.sin(i)**2

def randLoc(loc: list, d=0.000025, n=5):
    import random
    import time
    import math
    # deepcopy loc
    result = []
    for i in loc:
        result.append(i.copy())

    center = {"lat": 0, "lng": 0}
    for i in result:
        center["lat"] += i["lat"]
        center["lng"] += i["lng"]
    center["lat"] /= len(result)
    center["lng"] /= len(result)
    random.seed(time.time())
    for i in range(n):
        start = int(i*len(result)/n)
        end = int((i+1)*len(result)/n)
        offset = (2*random.random()-1) * d
        for j in range(start, end):
            distance = math.sqrt(
                (result[j]["lat"]-center["lat"])**2 + (result[j]["lng"]-center["lng"])**2
            )
            if 0 == distance:
                continue
            result[j]["lat"] +=  (result[j]["lat"]-center["lat"])/distance*offset*smooth(start, end, j)
            result[j]["lng"] +=  (result[j]["lng"]-center["lng"])/distance*offset*smooth(start, end, j)
    start = int(i*len(result)/n)
    end = len(result)
    offset = (2*random.random()-1) * d
    for j in range(start, end):
        distance = math.sqrt(
            (result[j]["lat"]-center["lat"])**2 + (result[j]["lng"]-center["lng"])**2
        )
        if 0 == distance:
            continue
        result[j]["lat"] +=  (result[j]["lat"]-center["lat"])/distance*offset*smooth(start, end, j)
        result[j]["lng"] +=  (result[j]["lng"]-center["lng"])/distance*offset*smooth(start, end, j)
    return result

def fixLockT(loc: list, v, dt):
    fixedLoc = []
    t = 0
    T = []
    T.append(geodistance(loc[1],loc[0])/v)
    a = loc[0].copy()
    b = loc[1].copy()
    j = 0
    while t < T[0]:
        xa = a["lat"] + j*(b["lat"]-a["lat"])/(max(1, int(T[0]/dt)))
        xb = a["lng"] + j*(b["lng"]-a["lng"])/(max(1, int(T[0]/dt)))
        fixedLoc.append({"lat": xa, "lng": xb})
        j += 1
        t += dt
    for i in range(1, len(loc)):
        T.append(geodistance(loc[(i+1)%len(loc)],loc[i])/v + T[-1])
        a = loc[i].copy()
        b = loc[(i+1)%len(loc)].copy()
        j = 0
        while t < T[i]:
            xa = a["lat"] + j*(b["lat"]-a["lat"])/(max(1, int((T[i]-T[i-1])/dt)))
            xb = a["lng"] + j*(b["lng"]-a["lng"])/(max(1, int((T[i]-T[i-1])/dt)))
            fixedLoc.append({"lat": xa, "lng": xb})
            j += 1
            t += dt
    return fixedLoc

async def run1(dvt, loc: list, v, dt=0.2):
    fixedLoc = fixLockT(loc, v, dt)
    nList = (5, 6, 7, 8, 9)
    n = nList[random.randint(0, len(nList)-1)]
    if not fixedLoc:
        raise ValueError("路线没有可发送的坐标。")
    fixedLoc = randLoc(fixedLoc, n=n)  # a path will be divided into n parts for random route
    clock = time.monotonic()
    for i in fixedLoc:
        # utils.setLoc(bd09Towgs84(i))
        current_position = bd09Towgs84(i)
        await location.set_location(dvt, **current_position)
        write_current_location(current_position)
        await asyncio.sleep(max(0, dt - (time.monotonic() - clock)))
        clock = time.monotonic()


def truncated_gaussian(rng: random.Random, stddev: float, limit: float) -> float:
    while True:
        sample = rng.gauss(0, stddev)
        if abs(sample) <= limit:
            return sample


def session_paces(rng: random.Random) -> tuple[int, ...]:
    return tuple(
        base + round(truncated_gaussian(rng, TRACK_PACE_STDDEV, TRACK_PACE_LIMIT))
        for base in TRACK_PACE_SECONDS
    )


def random_anchors(length: float, interval: float, rng: random.Random) -> list[float]:
    """Vary spacing by up to 35%, leaving room for a full final interval."""
    low, high = 0.65 * interval, 1.35 * interval
    anchors = [0.0]
    while (remaining := length - anchors[-1]) > high:
        step = rng.uniform(low, min(high, remaining - low))
        anchors.append(anchors[-1] + step)
    return [*anchors, length]


class KilometerPace:
    SAMPLE_DISTANCE = 100
    SPEED_STDDEV = 0.055
    MAX_SPEED_OFFSET = 0.08

    def __init__(self, duration: int, rng: random.Random):
        self.duration = duration
        self.seconds_per_meter = duration / 1000
        self.anchors = random_anchors(1000, self.SAMPLE_DISTANCE, rng)
        widths = [b - a for a, b in pairwise(self.anchors)]
        speed_offsets = [
            truncated_gaussian(rng, self.SPEED_STDDEV, self.MAX_SPEED_OFFSET)
            for _ in self.anchors[1:-1]
        ]

        # Integrate seconds per metre over distance to fix the total split time.
        pace_factors = [1 / (1 + offset) for offset in speed_offsets]
        # Each interior anchor contributes half the width of each adjacent interval.
        weights = [left + right for left, right in pairwise(widths)]
        mean = math.fsum(w * p for w, p in zip(weights, pace_factors, strict=True)) / math.fsum(weights)
        centered = [factor - mean for factor in pace_factors]
        fast_limit = 1 / (1 + self.MAX_SPEED_OFFSET) - 1
        slow_limit = 1 / (1 - self.MAX_SPEED_OFFSET) - 1
        scale = 1 / max(1, min(centered) / fast_limit, max(centered) / slow_limit)
        self.pace_factors = [1.0, *(1 + offset * scale for offset in centered), 1.0]

        interval_times = (
            self.seconds_per_meter * width * (a + b) / 2
            for width, (a, b) in zip(widths, pairwise(self.pace_factors), strict=True)
        )
        self.anchor_times = list(accumulate(interval_times, initial=0.0))
        self.anchor_times[-1] = duration

    def distance_at(self, elapsed: float) -> float:
        if elapsed >= self.duration:
            return 1000.0
        index = bisect_right(self.anchor_times, elapsed) - 1
        local_time = (elapsed - self.anchor_times[index]) / self.seconds_per_meter
        start, end = self.pace_factors[index], self.pace_factors[index + 1]
        slope = (end - start) / (self.anchors[index + 1] - self.anchors[index])
        # Invert the integral of the linearly interpolated pace on this interval.
        distance = 2 * local_time / (start + math.sqrt(start * start + 2 * slope * local_time))
        return self.anchors[index] + distance


class TrackLap:
    def __init__(self, points: list[dict]):
        self.points = points
        self.distances = [0.0]
        for start, end in pairwise(points):
            self.distances.append(self.distances[-1] + geodistance(start, end))
        self.length = self.distances[-1]
        if not math.isfinite(self.length) or self.length <= 0:
            raise ValueError("操场路线没有有效的环线距离。")

    def position_at(self, distance: float) -> dict:
        if distance >= self.length:
            return self.points[-1]
        index = bisect_right(self.distances, distance)
        start, end = self.points[index - 1], self.points[index]
        start_distance, end_distance = self.distances[index - 1], self.distances[index]
        fraction = (distance - start_distance) / (end_distance - start_distance)
        return {axis: start[axis] + fraction * (end[axis] - start[axis]) for axis in ("lat", "lng")}


def smoothstep(t: float) -> float:
    return t * t * (3 - 2 * t)


class TrackRoute:
    SHIFT_STDDEV = 1.0  # Metres per axis before circular truncation.
    MAX_SHIFT = 1.75
    TRANSITION_DISTANCE = 25
    OFFSET_INTERVAL = 10
    OFFSET_STDDEV = 1.0
    MAX_OFFSET = 1.5
    INTERPOLATION_INTERVAL = 2

    def __init__(self, points: list[dict]):
        self.base = TrackLap(points + points[:1])
        self.center = tuple(
            (min(p[axis] for p in points) + max(p[axis] for p in points)) / 2
            for axis in ("lat", "lng")
        )
        self.sample_distances = {
            *self.base.distances,
            *range(self.INTERPOLATION_INTERVAL, math.ceil(self.base.length), self.INTERPOLATION_INTERVAL),
        }
        self.next_shift = None

    def sample_shift(self, rng: random.Random) -> tuple[float, float]:
        while True:
            east = rng.gauss(0, self.SHIFT_STDDEV)
            north = rng.gauss(0, self.SHIFT_STDDEV)
            if math.hypot(east, north) <= self.MAX_SHIFT:
                return east, north

    def new_lap(self, rng: random.Random) -> TrackLap:
        shift = self.next_shift if self.next_shift is not None else self.sample_shift(rng)
        self.next_shift = self.sample_shift(rng)
        anchors = random_anchors(self.base.length, self.OFFSET_INTERVAL, rng)
        offsets = [0.0]
        offsets.extend(truncated_gaussian(rng, self.OFFSET_STDDEV, self.MAX_OFFSET) for _ in anchors[1:-1])
        offsets.append(0.0)

        # Only the end of this lap blends into the next translation. Both
        # sides of a seam use the same vector on the same original point.
        transition = min(self.TRANSITION_DISTANCE, self.base.length)
        points = []
        for distance in sorted(self.sample_distances.union(anchors)):
            point = self.base.position_at(distance)
            remaining = self.base.length - distance
            if remaining <= 0:
                east, north = self.next_shift
            elif remaining >= transition:
                east, north = shift
            else:
                weight = smoothstep(1 - remaining / transition)
                east = shift[0] + weight * (self.next_shift[0] - shift[0])
                north = shift[1] + weight * (self.next_shift[1] - shift[1])

            if 0 < distance < self.base.length:
                index = bisect_right(anchors, distance)
                start, end = anchors[index - 1], anchors[index]
                weight = smoothstep((distance - start) / (end - start))
                offset = offsets[index - 1] + weight * (offsets[index] - offsets[index - 1])
                bearing = Geodesic.WGS84.Inverse(*self.center, point["lat"], point["lng"])["azi2"]
                east += offset * math.sin(math.radians(bearing))
                north += offset * math.cos(math.radians(bearing))

            shifted = Geodesic.WGS84.Direct(
                point["lat"], point["lng"], math.degrees(math.atan2(east, north)), math.hypot(east, north)
            )
            points.append({"lat": shifted["lat2"], "lng": shifted["lon2"]})
        return TrackLap(points)


async def run_track(dvt, loc: list, dt=0.2) -> None:
    route = TrackRoute([bd09Towgs84(point) for point in loc])
    lap_rng = random.Random()
    lap = route.new_lap(lap_rng)
    next_lap = route.new_lap(lap_rng)
    lap_start = 0.0

    pace_rng = random.Random()
    durations = session_paces(pace_rng)
    print(f"本次目标配速 {track_pace_label(durations)}，3 公里后保持本次末段配速", flush=True)
    kilometer = 0
    kilometer_start = 0
    pace = KilometerPace(durations[0], pace_rng)
    started_at = time.monotonic()
    tick = 0
    while True:
        elapsed = tick * dt
        while elapsed >= kilometer_start + pace.duration:
            kilometer_start += pace.duration
            kilometer += 1
            pace_index = min(kilometer, len(durations) - 1)
            pace = KilometerPace(durations[pace_index], pace_rng)
        distance = 1000 * kilometer + pace.distance_at(elapsed - kilometer_start)
        while distance >= lap_start + lap.length:
            lap_start += lap.length
            lap = next_lap or route.new_lap(lap_rng)
            next_lap = None
        position = lap.position_at(distance - lap_start)
        await location.set_location(dvt, **position)
        write_current_location(position)
        if next_lap is None:
            next_lap = route.new_lap(lap_rng)

        # Use absolute deadlines so slow sends do not accumulate delay.
        now = time.monotonic()
        tick = max(tick + 1, math.ceil((now - started_at) / dt))
        await asyncio.sleep(max(0.0, started_at + tick * dt - now))


async def run(dvt, loc: list, v, d=15):
    random.seed(time.time())
    while True:
        vRand = 1000/(1000/v-(2*random.random()-1)*d)
        await run1(dvt, loc, vRand)
        print("跑完一圈了")
