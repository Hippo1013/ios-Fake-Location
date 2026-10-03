"""Classic iOS location protocol, with each command socket explicitly closed.

Wire format follows pymobiledevice3.services.simulate_location.DtSimulateLocation.
"""
import struct


class LegacyLocationSimulation:
    SERVICE_NAME = "com.apple.dt.simulatelocation"

    def __init__(self, lockdown):
        self.lockdown = lockdown

    async def _send(self, payload: bytes) -> None:
        service = await self.lockdown.start_lockdown_developer_service(self.SERVICE_NAME)
        try:
            await service.sendall(payload)
        finally:
            await service.close()

    async def set(self, latitude: float, longitude: float) -> None:
        lat, lng = str(latitude).encode(), str(longitude).encode()
        await self._send(
            struct.pack(">II", 0, len(lat)) + lat + struct.pack(">I", len(lng)) + lng
        )

    async def clear(self) -> None:
        await self._send(struct.pack(">I", 1))
