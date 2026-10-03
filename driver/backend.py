from contextlib import asynccontextmanager

from packaging.version import Version
from pymobiledevice3.lockdown import create_using_usbmux
from pymobiledevice3.services.dvt.instruments.dvt_provider import DvtProvider
from pymobiledevice3.services.dvt.instruments.location_simulation import LocationSimulation

from driver.legacy_location import LegacyLocationSimulation
from driver.location import LocationSession
from init.developer_image import ensure_developer_image
from init.tunnel import tunnel
from util.runtime import status


def uses_tunnel(product_version: str) -> bool:
    return Version(product_version) >= Version("17.0")


@asynccontextmanager
async def open_location_session(device, image_dir=None):
    if not uses_tunnel(device.product_version):
        status("connecting", "正在建立传统 USB 定位连接……")
        async with await create_using_usbmux(
            serial=device.udid, connection_type="USB", autopair=False,
        ) as lockdown:
            await ensure_developer_image(lockdown, image_dir=image_dir)
            status("connecting", "正在打开传统定位服务……")
            yield LocationSession(LegacyLocationSimulation(lockdown))
        return

    status("tunnel", "正在建立 USB 定位连接……")
    async with tunnel(device.udid) as rsd:
        await ensure_developer_image(rsd)
        status("connecting", "正在打开定位服务……")
        async with DvtProvider(rsd) as dvt, LocationSimulation(dvt) as simulator:
            yield LocationSession(simulator)
