import asyncio
import random
import unittest
from itertools import pairwise
from statistics import mean
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import main
import run
from driver import connect
from driver.location import LocationSession
from init import developer_image, tunnel
from util import environment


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
        split_distances = {0: 0, 343: 1000, 678: 2000, 1007: 3000, 1336: 4000}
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
            if clock > 1336:
                raise asyncio.CancelledError

        with (
            patch('run.time', SimpleNamespace(monotonic=lambda: clock)),
            patch('run.asyncio.sleep', sleep),
            patch('run.bd09Towgs84', side_effect=lambda point: point),
            patch.object(run.TrackRoute, 'new_lap', lambda route, rng: route.base),
            patch('run.write_current_location'),
        ):
            with self.assertRaises(asyncio.CancelledError):
                await run.run_track(SimpleNamespace(set=send), [start, turn, start], dt=1)

        self.assertEqual(sent.keys(), split_distances.keys())
        half_lap = run.geodistance(start, turn)
        for second, distance in split_distances.items():
            lap_offset = distance % (2 * half_lap)
            expected = min(lap_offset, 2 * half_lap - lap_offset)
            self.assertAlmostEqual(run.geodistance(start, sent[second]), expected, places=6)

    def test_track_speed_varies_within_bounds_and_preserves_the_kilometer_average(self):
        rng = random.Random(17)
        for duration in (343, 335, 329):
            with self.subTest(duration=duration):
                profile = run.KilometerPace(duration, rng)
                self.assertEqual(len(profile.anchor_times), 11)
                for index, elapsed in enumerate(profile.anchor_times):
                    self.assertAlmostEqual(profile.distance_at(elapsed), index * 100, places=8)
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

    def test_track_laps_vary_radially_with_a_common_start(self):
        points = [
            {'lat': 30.0, 'lng': 120.0},
            {'lat': 30.0, 'lng': 120.001},
            {'lat': 30.001, 'lng': 120.001},
            {'lat': 30.001, 'lng': 120.0},
        ]
        route = run.TrackRoute(points)
        rng = random.Random(38)
        first = route.new_lap(rng)
        second = route.new_lap(rng)
        center = dict(zip(('lat', 'lng'), route.center))
        self.assertEqual(route.anchors[:4], [0.0, 10, 20, 30])
        self.assertEqual(route.base.points, [*points, points[0]])
        self.assertNotEqual(first.points, second.points)
        for lap in (first, second):
            self.assertEqual(lap.position_at(0), points[0])
            self.assertEqual(lap.position_at(lap.length), points[0])
            signed_offsets = []
            for (_, base, _), actual in zip(route.samples, lap.points, strict=True):
                radial = run.geodistance(center, actual) - run.geodistance(center, base)
                self.assertAlmostEqual(abs(radial), run.geodistance(base, actual), places=5)
                signed_offsets.append(radial)
            self.assertGreater(max(signed_offsets), 0.2)
            self.assertLess(min(signed_offsets), -0.2)
            self.assertLessEqual(max(map(abs, signed_offsets)), 1.50001)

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
