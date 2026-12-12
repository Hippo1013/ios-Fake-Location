import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from driver import backend
from driver.legacy_location import LegacyLocationSimulation
from init import developer_image
from init import init as device_init


def context(value):
    result = MagicMock()
    result.__aenter__ = AsyncMock(return_value=value)
    result.__aexit__ = AsyncMock(return_value=False)
    return result


class CompatibilityTests(unittest.IsolatedAsyncioTestCase):
    def test_transport_version_boundaries(self):
        for version in ('11.4', '12.5.7', '15.8', '16.0', '16.7.12'):
            with self.subTest(version=version):
                self.assertFalse(backend.uses_tunnel(version))
        for version in ('17.0', '17.3.1', '17.4', '18.2', '26.4', '27.0.1', '28.0'):
            with self.subTest(version=version):
                self.assertTrue(backend.uses_tunnel(version))

    async def test_old_ios_does_not_query_nonexistent_developer_mode(self):
        for version in ('11.4', '12.5.7', '15.8'):
            with self.subTest(version=version):
                lockdown = SimpleNamespace(
                    udid='device', product_version=version, product_type='old-iphone',
                    has_developer_mode=False, get_developer_mode_status=AsyncMock(),
                )
                with patch.object(device_init.connect, 'get_usbmux_lockdownclient', AsyncMock(return_value=context(lockdown))), \
                     patch.object(device_init, 'status'):
                    device = await device_init.init()
                self.assertEqual(device.udid, 'device')
                lockdown.get_developer_mode_status.assert_not_awaited()

    async def test_ios16_and_newer_require_developer_mode(self):
        for version in ('16.7', '17.0', '27.0.1'):
            with self.subTest(version=version):
                lockdown = SimpleNamespace(
                    udid='device', product_version=version, product_type='iphone',
                    has_developer_mode=True, get_developer_mode_status=AsyncMock(return_value=False),
                )
                with patch.object(device_init.connect, 'get_usbmux_lockdownclient', AsyncMock(return_value=context(lockdown))), \
                     patch.object(device_init, 'status'):
                    with self.assertRaisesRegex(RuntimeError, '开发者模式未开启'):
                        await device_init.init()

    async def test_legacy_backend_never_opens_a_tunnel(self):
        device = SimpleNamespace(udid='same-device', product_version='16.7')
        lockdown = object()
        provider_context = context(lockdown)
        with patch.object(backend, 'create_using_usbmux', AsyncMock(return_value=provider_context)) as connect, \
             patch.object(backend, 'tunnel') as tunnel, \
             patch.object(backend, 'ensure_developer_image', AsyncMock()) as image, \
             patch.object(backend, 'status'):
            async with backend.open_location_session(device) as session:
                self.assertIsInstance(session.simulator, LegacyLocationSimulation)
                self.assertIs(session.simulator.lockdown, lockdown)
        tunnel.assert_not_called()
        connect.assert_awaited_once_with(serial='same-device', connection_type='USB', autopair=False)
        image.assert_awaited_once_with(lockdown, image_dir=None)
        provider_context.__aexit__.assert_awaited_once()

    async def test_modern_backends_use_rsd_and_dvt(self):
        for version in ('17.0', '17.3.1', '17.4', '18.2', '26.4', '27.0.1'):
            with self.subTest(version=version):
                rsd, dvt, simulator = object(), object(), object()
                device = SimpleNamespace(udid='same-device', product_version=version)
                with patch.object(backend, 'tunnel', return_value=context(rsd)) as tunnel, \
                     patch.object(backend, 'DvtProvider', return_value=context(dvt)), \
                     patch.object(backend, 'LocationSimulation', return_value=context(simulator)), \
                     patch.object(backend, 'create_using_usbmux', AsyncMock()) as classic, \
                     patch.object(backend, 'ensure_developer_image', AsyncMock()) as image, \
                     patch.object(backend, 'status'):
                    async with backend.open_location_session(device) as session:
                        self.assertIs(session.simulator, simulator)
                classic.assert_not_awaited()
                image.assert_awaited_once_with(rsd)
                tunnel.assert_called_once_with('same-device')

    async def test_image_failure_never_opens_location_service(self):
        device = SimpleNamespace(udid='device', product_version='27.0.1')
        with patch.object(backend, 'tunnel', return_value=context(object())), \
             patch.object(backend, 'ensure_developer_image', AsyncMock(side_effect=RuntimeError('image failed'))), \
             patch.object(backend, 'DvtProvider') as dvt, patch.object(backend, 'status'):
            with self.assertRaisesRegex(RuntimeError, 'image failed'):
                async with backend.open_location_session(device):
                    self.fail('should not reach location')
        dvt.assert_not_called()

    async def test_legacy_packets_and_connections(self):
        service = SimpleNamespace(sendall=AsyncMock(), close=AsyncMock())
        lockdown = SimpleNamespace(start_lockdown_developer_service=AsyncMock(return_value=service))
        simulation = LegacyLocationSimulation(lockdown)
        await simulation.set(30.0, 120.0)
        await simulation.clear()
        set_payload = service.sendall.await_args_list[0].args[0]
        self.assertEqual(set_payload, struct.pack('>II', 0, 4) + b'30.0' + struct.pack('>I', 5) + b'120.0')
        self.assertEqual(service.sendall.await_args_list[1].args[0], struct.pack('>I', 1))
        self.assertEqual(service.close.await_count, 2)

    async def test_legacy_send_error_still_closes_connection(self):
        service = SimpleNamespace(sendall=AsyncMock(side_effect=ConnectionError()), close=AsyncMock())
        lockdown = SimpleNamespace(start_lockdown_developer_service=AsyncMock(return_value=service))
        with self.assertRaises(ConnectionError):
            await LegacyLocationSimulation(lockdown).set(30, 120)
        service.close.assert_awaited_once()

    def test_local_image_pair_and_missing_signature(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'12.5').mkdir()
            image = root/'12.5/DeveloperDiskImage.dmg'
            signature = root/'12.5/DeveloperDiskImage.dmg.signature'
            image.write_bytes(b'image fixture')
            with self.assertRaisesRegex(RuntimeError, '不完整'):
                developer_image.find_legacy_image(root, '12.5.7')
            signature.write_bytes(b'signature fixture')
            self.assertEqual(developer_image.find_legacy_image(root, '12.5.7'), (image, signature))

    async def test_missing_upstream_image_has_actionable_message(self):
        provider = SimpleNamespace(product_version='10.3.4')
        mounter = SimpleNamespace(is_image_mounted=AsyncMock(return_value=False))
        with patch.object(developer_image, 'MobileImageMounterService', return_value=context(mounter)), \
             patch.object(developer_image, 'auto_mount', AsyncMock(side_effect=developer_image.DeveloperDiskImageNotFoundError())), \
             patch.object(developer_image, 'status'):
            with self.assertRaisesRegex(RuntimeError, 'imageDir'):
                await developer_image.ensure_developer_image(provider)


if __name__ == '__main__':
    unittest.main()
