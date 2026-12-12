import asyncio
from contextlib import asynccontextmanager

from pymobiledevice3.exceptions import UserspaceTunnelUnavailableError
from pymobiledevice3.remote.rsd_tunnel import PreferredRsdTunnel


@asynccontextmanager
async def tunnel(udid: str):
    """Keep RSD and its userspace network stack in the worker's event loop."""
    handle = PreferredRsdTunnel(serial=udid, autopair=False)
    try:
        try:
            rsd = await asyncio.wait_for(handle.aopen(), timeout=60)
        except UserspaceTunnelUnavailableError as exc:
            raise RuntimeError(
                "无法建立定位通道。iOS 17.0–17.3 请保留 USB 连接，"
                "并让电脑和手机连接到支持 Bonjour 发现的同一局域网。"
            ) from exc
        except TimeoutError as exc:
            raise RuntimeError("USB 定位连接超时，请检查连接并保持手机解锁。") from exc
        yield rsd
    finally:
        await asyncio.wait_for(handle.aclose(), timeout=5)
