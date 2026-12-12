import asyncio
import math
import random
import unittest
from itertools import pairwise
from pathlib import Path
from statistics import mean
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import main
import run
from driver import connect
from driver.location import LocationSession
from init import developer_image, tunnel
from util import curve, environment, route as route_utils


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancelled_route_clears_before_exit(self):
        simulator = SimpleNamespace(set=AsyncMock(), clear=AsyncMock())
        session = LocationSession(simulator)
        sent = asyncio.Event()

        async def route(session, *_):
            await session.set(30, 120)
            sent.set()
            await asyncio.Event().wait()

        with patch('run.run', route), patch('driver.location.status'), patch('main.status'):
            task = asyncio.create_task(main.simulate(session, [], 3))
            await sent.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        simulator.clear.assert_awaited_once()

    async def test_failed_first_send_still_attempts_clear(self):
        simulator = SimpleNamespace(set=AsyncMock(side_effect=ConnectionError('USB lost')), clear=AsyncMock())
        session = LocationSession(simulator)

        async def route(session, *_):
            await session.set(30, 120)

        with patch('run.run', route), patch('main.status'), patch('driver.location.status') as status:
            with self.assertRaises(ConnectionError):
                await main.simulate(session, [], 3)
            status.assert_not_called()
        simulator.clear.assert_awaited_once()

    async def test_clear_failure_is_not_reported_as_stopped(self):
        session = SimpleNamespace(attempted=True, clear=AsyncMock(side_effect=ConnectionError('USB lost')))
        with patch('run.run', AsyncMock()), patch('main.status'):
            with self.assertRaisesRegex(RuntimeError, '无法确认'):
                await main.simulate(session, [], 3)

    async def test_no_clear_before_any_location_attempt(self):
        session = SimpleNamespace(attempted=False, clear=AsyncMock())
        with patch('run.run', AsyncMock(side_effect=asyncio.CancelledError)):
            with self.assertRaises(asyncio.CancelledError):
                await main.simulate(session, [], 3)
        session.clear.assert_not_awaited()

    async def test_position_not_published_on_failed_send(self):
        session = SimpleNamespace(set=AsyncMock(side_effect=ConnectionError('send failed')))
        with patch('run.fixLockT', return_value=[{'lat': 30, 'lng': 120}]), \
             patch('run.randLoc', side_effect=lambda points, **_: points), \
             patch('run.write_current_location') as publish:
            with self.assertRaises(ConnectionError):
                await run.run1(session, [], 3)
            publish.assert_not_called()

    async def test_successful_send_publishes_wgs84(self):
        point = {'lat': 30, 'lng': 120}
        session = SimpleNamespace(set=AsyncMock())
        with patch('run.fixLockT', return_value=[point]), \
             patch('run.randLoc', side_effect=lambda points, **_: points), \
             patch('run.write_current_location') as publish:
            await run.run1(session, [], 3, dt=0)
        expected = run.bd09Towgs84(point)
        session.set.assert_awaited_once_with(expected['lat'], expected['lng'])
        publish.assert_called_once_with(expected)

    async def test_track_pacing_is_selected_by_route_file(self):
        points = [{'lat': 30, 'lng': 120}, {'lat': 30.001, 'lng': 120}]
        session = SimpleNamespace(attempted=False)
        for route_file in ('ZJG_route.txt', 'HN_route.txt', 'YQ_route.txt', 'DuanQiao_route.txt'):
            with self.subTest(route_file=route_file):
                regular_route = route_file == 'DuanQiao_route.txt'
                config = SimpleNamespace(routeConfig=route_file, v=3.3 if regular_route else None)
                with (
                    patch('config.config', config),
                    patch('init.route.get_route', return_value=points),
                    patch('init.init.init', new_callable=AsyncMock),
                    patch('driver.backend.open_location_session') as open_session,
                    patch('run.run_track', new_callable=AsyncMock) as track,
                    patch('run.run', new_callable=AsyncMock) as regular,
                ):
                    open_session.return_value.__aenter__.return_value = session
                    await main.run_session()
                if regular_route:
                    regular.assert_awaited_once_with(session, points, 3.3)
                    track.assert_not_awaited()
                else:
                    track.assert_awaited_once_with(session, points)
                    regular.assert_not_awaited()

    async def test_track_pacing_wraps_the_loop_and_continues_after_three_km(self):
        start = {'lat': 0.0, 'lng': 0.0}
        turn = {'lat': 0.0, 'lng': 0.009}
        split_distances = {0: 0, 325: 1000, 675: 2000, 995: 3000, 1315: 4000}
        clock = 0.0
        sent = {}

        async def send(lat, lng):
            nonlocal clock
            if clock in split_distances:
                sent[clock] = {'lat': lat, 'lng': lng}
            clock += 0.04

        async def sleep(delay):
            nonlocal clock
            clock += delay
            if clock > max(split_distances):
                raise asyncio.CancelledError

        with (
            patch('run.session_paces', return_value=(325, 350, 320)) as sample,
            patch('run.time', SimpleNamespace(monotonic=lambda: clock)),
            patch('run.asyncio.sleep', sleep),
            patch('run.bd09Towgs84', side_effect=lambda point: point),
            patch.object(run.TrackRoute, 'new_lap', lambda route, rng: route.base),
            patch('run.write_current_location'),
        ):
            with self.assertRaises(asyncio.CancelledError):
                await run.run_track(SimpleNamespace(set=send), [start, turn, start], dt=1)

        sample.assert_called_once()
        self.assertEqual(sent.keys(), split_distances.keys())
        half_lap = run.geodistance(start, turn)
        for second, distance in split_distances.items():
            lap_offset = distance % (2 * half_lap)
            expected = min(lap_offset, 2 * half_lap - lap_offset)
            self.assertAlmostEqual(run.geodistance(start, sent[second]), expected, places=6)

    def test_track_session_pace_sampling(self):
        rng = MagicMock()
        rng.gauss.side_effect = [30.1, -30.2, -30, 30, 0.7]
        self.assertEqual(run.session_paces(rng), (313, 365, 330))
        self.assertEqual(rng.gauss.call_count, 5)
        rng = random.Random(77)
        plans = [run.session_paces(rng) for _ in range(100)]
        for base, splits in zip(route_utils.TRACK_PACE_SECONDS, zip(*plans), strict=True):
            self.assertLess(min(splits), base)
            self.assertGreater(max(splits), base)
            self.assertLessEqual(max(abs(t - base) for t in splits), 30)

    def test_track_speed_varies_within_bounds_and_preserves_the_kilometer_average(self):
        rng = random.Random(17)
        for duration in (299, 329, 335, 343, 373):
            with self.subTest(duration=duration):
                profile = run.KilometerPace(duration, rng)
                widths = [b - a for a, b in pairwise(profile.anchors)]
                self.assertTrue(all(65 <= w <= 135 for w in widths))
                self.assertGreater(len(set(widths)), 1)
                for distance, elapsed in zip(profile.anchors, profile.anchor_times, strict=True):
                    self.assertAlmostEqual(profile.distance_at(elapsed), distance, places=8)
                # Integrate independently at each 100 m mark, even between random anchors.
                for distance in range(100, 1001, 100):
                    elapsed = 0.0
                    for i, width in enumerate(widths):
                        span = min(width, distance - profile.anchors[i])
                        if span <= 0:
                            break
                        # Simpson's rule is exact for a cubic, including partial spans.
                        value = profile.segments[i].value
                        u = span / width
                        average = (value(0) + 4 * value(u / 2) + value(u)) / 6
                        elapsed += average * span * duration / 1000
                    self.assertAlmostEqual(profile.distance_at(elapsed), distance, places=8)
                self.assertAlmostEqual(elapsed, duration, places=9)
                distances = [profile.distance_at(tick / 5) for tick in range(duration * 5 + 1)]
                speeds = [(end - start) * 5 for start, end in pairwise(distances)]
                target = 1000 / duration
                self.assertEqual(distances[0], 0)
                self.assertEqual(distances[-1], 1000)
                self.assertAlmostEqual(mean(speeds), target, places=12)
                self.assertGreaterEqual(min(speeds), target * 0.92 - 1e-9)
                self.assertLessEqual(max(speeds), target * 1.08 + 1e-9)
                self.assertLess(min(speeds), target * 0.99)
                self.assertGreater(max(speeds), target * 1.01)

    def test_track_split_boundaries_minimize_speed_change(self):
        rng = random.Random(5)
        for plan in ((343, 335, 329), (313, 365, 299), (373, 305, 359)):
            profiles = [run.KilometerPace.for_split(plan, i, rng) for i in range(5)]
            self.assertEqual([p.duration for p in profiles], [*plan, plan[-1], plan[-1]])
            self.assertNotEqual(profiles[-1].segments, profiles[-2].segments)
            for p in profiles:
                elapsed = 0
                for (left, right), segment in zip(pairwise(p.anchors), p.segments, strict=True):
                    for k in range(21):
                        speed = 1 / segment.value(k / 20)
                        self.assertTrue(0.92 - 1e-12 <= speed <= 1.08 + 1e-12)
                    area = (segment.value(0) + 4 * segment.value(0.5) + segment.value(1)) / 6
                    elapsed += (right - left) * area * p.seconds_per_meter
                self.assertAlmostEqual(elapsed, p.duration, places=9)
            for before, after in pairwise(profiles):
                a = 1 / (before.seconds_per_meter * before.segments[-1].value(1))
                b = 1 / (after.seconds_per_meter * after.segments[0].value(0))
                fast, slow = sorted((before.duration, after.duration))
                gap = max(0, 920 / fast - 1080 / slow)
                self.assertAlmostEqual(abs(a - b), gap, places=10)

    def test_track_noise_has_distance_correlation_and_bounded_smooth_segments(self):
        for noise in (run.TrackRoute.LATERAL, run.KilometerPace.SPEED):
            rng = random.Random(32)
            anchors, widths, values = noise.sample(3000 * noise.interval, rng)
            self.assertEqual(len(anchors), len(values) + 2)
            self.assertTrue(all(0.65 * noise.interval <= h <= 1.35 * noise.interval for h in widths))
            self.assertLessEqual(max(map(abs, values)), noise.limit)
            variance = mean(v * v for v in values)
            self.assertGreater(variance, (0.4 * noise.limit) ** 2)
            adjacent = mean(a * b for a, b in pairwise(values)) / variance
            self.assertTrue(0.25 < adjacent < 0.5)
            knots = [0, *values, 0]
            segments = curve.bounded_segments(widths, knots)
            slope = 0
            for (a, b), h, segment in zip(pairwise(knots), widths, segments, strict=True):
                self.assertAlmostEqual(segment.value(0), a)
                self.assertAlmostEqual(segment.value(1), b)
                self.assertAlmostEqual(segment.derivative(0) / h, slope)
                slope = segment.derivative(1) / h
                for k in range(1, 10):
                    self.assertTrue(min(a, b) <= segment.value(k / 10) <= max(a, b))
            self.assertAlmostEqual(slope, 0)

    def test_track_laps_share_only_their_adjacent_endpoints(self):
        for filename in sorted(route_utils.TRACK_ROUTES):
            with self.subTest(filename=filename):
                source = Path(__file__).resolve().parents[1] / filename
                points = [run.bd09Towgs84(p) for p in route_utils.parse_route(source.read_text())]
                route = run.TrackRoute(points)
                rng = random.Random(38)
                laps = [route.new_lap(rng) for _ in range(3)]
                self.assertEqual(route.base.points, [*points, points[0]])
                for first, second in pairwise(laps):
                    self.assertEqual(first.points[-1], second.points[0])
                    self.assertNotEqual(first.points[0], second.points[0])
                    self.assertLessEqual(run.geodistance(points[0], first.points[0]), 1.75001)
                    self.assertAlmostEqual(first.length, sum(run.geodistance(a, b)
                                           for a, b in pairwise(first.points)), places=8)

    def test_track_translation_is_a_bounded_vector_with_a_smooth_join(self):
        points = [{'lat': 30.0, 'lng': 120.0}, {'lat': 30.001, 'lng': 120.0}]
        route = run.TrackRoute(points)
        rng = MagicMock()
        rng.gauss.side_effect = [1.5, 1.5, 1.75, 0.0]
        self.assertEqual(route.sample_shift(rng), (1.75, 0.0))
        anchors = curve.random_anchors(route.base.length, 10, random.Random(3))
        self.assertTrue(all(6.5 <= b - a <= 13.5 for a, b in pairwise(anchors)))
        with (
            patch.object(route, 'sample_shift', side_effect=[(1.75, 0), (-1.75, 0)]),
            patch('util.curve.random_anchors', return_value=anchors),
            patch.object(route, 'local_offset', return_value=(0, 0)),
        ):
            lap = route.new_lap(random.Random(2))
        distances = sorted(route.sample_distances.union(anchors))
        east = []
        for distance, actual in zip(distances, lap.points, strict=True):
            base = route.base.position_at(distance)
            shift = run.geodistance(base, actual)
            self.assertLessEqual(shift, 1.75001)
            east.append(shift if actual['lng'] > base['lng'] else -shift)
            if distance <= route.base.length - 25:
                self.assertAlmostEqual(east[-1], 1.75, places=5)
        self.assertAlmostEqual(east[-1], -1.75, places=5)
        self.assertLess(max(abs(a - b) for a, b in pairwise(east)), 0.43)

    def test_track_local_offsets_follow_the_normal_and_include_corner_rounding(self):
        points = [{'lat': 30, 'lng': 120}, {'lat': 30, 'lng': 120.001},
                  {'lat': 30.001, 'lng': 120.001}, {'lat': 30.001, 'lng': 120}]
        route = run.TrackRoute(points)
        # On the eastbound straight, positive lateral motion points north
        # even near the beginning of the straight, away from its midpoint.
        east, north = route.local_offset(10, 1.25)
        self.assertAlmostEqual(east, 0, places=4)
        self.assertAlmostEqual(north, 1.25, places=4)
        vertex = route.base.distances[1]
        self.assertEqual(route.local_offset(vertex, 0), (0, 0))
        self.assertGreater(math.hypot(*route.local_offset(vertex - 2, 0)), 0.1)
        anchors = curve.random_anchors(route.base.length, 10, random.Random(38))
        with patch.object(route, 'sample_shift', return_value=(0, 0)), \
             patch('util.curve.random_anchors', return_value=anchors):
            lap = route.new_lap(random.Random(38))
        offsets = []
        for distance, actual in zip(sorted(route.sample_distances.union(anchors)), lap.points, strict=True):
            base = route.base.position_at(distance)
            self.assertLessEqual(run.geodistance(base, actual), 1.50001)
            if 6 < distance < vertex - 6:
                offsets.append((actual['lat'] - base['lat']) * 110850)
        self.assertGreater(max(offsets), 0.2)
        self.assertLess(min(offsets), -0.2)

    async def test_no_device_wait_is_cancellable(self):
        with patch('driver.connect.list_devices', AsyncMock(return_value=[])), patch('driver.connect.status'):
            task = asyncio.create_task(connect.get_usbmux_lockdownclient())
            await asyncio.sleep(0)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task

    async def test_multiple_devices_are_rejected(self):
        devices = [SimpleNamespace(connection_type='USB')] * 2
        with patch('driver.connect.list_devices', AsyncMock(return_value=devices)):
            with self.assertRaisesRegex(RuntimeError, '多台'):
                await connect.get_usbmux_lockdownclient()

    async def test_locked_connection_is_closed(self):
        locked = SimpleNamespace(all_values={'PasswordProtected': True}, close=AsyncMock())
        devices = [SimpleNamespace(connection_type='USB', serial='test-udid')]
        with patch('driver.connect.list_devices', AsyncMock(return_value=devices)), \
             patch('driver.connect.create_using_usbmux', AsyncMock(return_value=locked)), \
             patch('driver.connect.status'), \
             patch('driver.connect.asyncio.sleep', AsyncMock(side_effect=asyncio.CancelledError)):
            with self.assertRaises(asyncio.CancelledError):
                await connect.get_usbmux_lockdownclient()
        locked.close.assert_awaited_once()

    async def test_mount_existing_image_does_not_reinstall(self):
        mounter = MagicMock()
        mounter.__aenter__ = AsyncMock(return_value=mounter)
        mounter.__aexit__ = AsyncMock(return_value=False)
        mounter.is_image_mounted = AsyncMock(return_value=True)
        with patch.object(developer_image, 'MobileImageMounterService', return_value=mounter), \
             patch.object(developer_image, 'image_type_for_device', return_value='Personalized'), \
             patch.object(developer_image, 'auto_mount', AsyncMock()) as mount, \
             patch.object(developer_image, 'status'):
            await developer_image.ensure_developer_image(object())
        mount.assert_not_awaited()

    async def test_mount_uses_same_rsd_and_rechecks_result(self):
        rsd = SimpleNamespace(product_version="27.0.1")
        mounter = MagicMock()
        mounter.__aenter__ = AsyncMock(return_value=mounter)
        mounter.__aexit__ = AsyncMock(return_value=False)
        mounter.is_image_mounted = AsyncMock(side_effect=[False, False])
        with patch.object(developer_image, 'MobileImageMounterService', return_value=mounter), \
             patch.object(developer_image, 'image_type_for_device', return_value='Personalized'), \
             patch.object(developer_image, 'auto_mount', AsyncMock()) as mount, \
             patch.object(developer_image, 'status'):
            with self.assertRaisesRegex(RuntimeError, '仍不可用'):
                await developer_image.ensure_developer_image(rsd)
        mount.assert_awaited_once_with(rsd)

    async def test_tunnel_cancel_releases_handle(self):
        entered = asyncio.Event()
        async def opening():
            entered.set()
            await asyncio.Event().wait()
        handle = SimpleNamespace(aopen=opening, aclose=AsyncMock())
        async def work():
            async with tunnel.tunnel('udid'):
                self.fail('Should not enter')
        with patch.object(tunnel, 'PreferredRsdTunnel', return_value=handle):
            task = asyncio.create_task(work())
            await entered.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        handle.aclose.assert_awaited_once()

    async def test_stop_during_startup_cancels_worker(self):
        entered = asyncio.Event()
        exited = asyncio.Event()
        async def work():
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                exited.set()
        async def stop(_):
            await entered.wait()
        with patch.object(main, 'run_session', work), patch.object(main, 'wait_for_stop', stop), \
             patch.object(main, 'status') as status:
            self.assertEqual(await main.async_main(), 0)
        self.assertTrue(exited.is_set())
        self.assertEqual(status.call_args.args[0], 'stopped')

    def test_old_dependency_rejected(self):
        with patch.object(environment, 'version', return_value='7.8.3'):
            with self.assertRaisesRegex(RuntimeError, '依赖不匹配'):
                environment.check_environment()


if __name__ == '__main__':
    unittest.main()
