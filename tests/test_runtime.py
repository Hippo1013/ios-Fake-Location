import asyncio
import unittest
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
