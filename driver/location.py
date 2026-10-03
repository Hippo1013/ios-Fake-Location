import asyncio

from util.runtime import status


class LocationSession:
    """Share lifecycle for both backends; publish only after a successful send."""
    def __init__(self, simulator):
        self.simulator = simulator
        self.attempted = False
        self.started = False

    async def set(self, lat: float, lng: float) -> None:
        self.attempted = True
        await asyncio.wait_for(self.simulator.set(lat, lng), timeout=10)
        if not self.started:
            self.started = True
            status("running", "正在定位：坐标已发送到设备。")

    async def clear(self) -> None:
        await asyncio.wait_for(self.simulator.clear(), timeout=5)


async def set_location(session: LocationSession, lat: float, lng: float):
    await session.set(lat, lng)


async def clear_location(session: LocationSession):
    await session.clear()
