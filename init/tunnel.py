import asyncio
from contextlib import asynccontextmanager

from pymobiledevice3.remote.rsd_tunnel import PreferredRsdTunnel


@asynccontextmanager
async def tunnel(udid: str):
    """Keep RSD and its userspace network stack in the worker's event loop."""
    handle = PreferredRsdTunnel(serial=udid, autopair=False)
    try:
        try:
            rsd = await asyncio.wait_for(handle.aopen(), timeout=60)
        except TimeoutError as exc:
            raise RuntimeError("USB 定位连接超时，请检查连接并保持手机解锁。") from exc
        yield rsd
    finally:
        await asyncio.wait_for(handle.aclose(), timeout=5)
