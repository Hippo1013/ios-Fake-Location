import asyncio
import logging
import math
import os
import signal
from pathlib import Path

import coloredlogs

from util.environment import check_environment
from util.route import is_track_route, track_pace_label
from util.runtime import status, stop_requested


async def simulate(session, points, speed, *, track_pace=False) -> None:
    import run

    try:
        if track_pace:
            await run.run_track(session, points)
        else:
            await run.run(session, points, speed)
    finally:
        if session.attempted:
            status("stopping", "正在清除模拟位置……")
            try:
                await session.clear()
            except Exception as exc:
                raise RuntimeError(
                    "清除模拟位置失败，无法确认手机已恢复真实定位。"
                    "请重新连接后重试；若仍未恢复，请重启手机。"
                ) from exc
            value = os.environ.get("REALRUN_LOCATION_PATH")
            if value:
                Path(value).unlink(missing_ok=True)
            print("已发送清除模拟位置请求。", flush=True)


async def run_session() -> None:
    import config
    from driver.backend import open_location_session
    from init import init, route

    route_file = config.config.routeConfig
    points = route.get_route()
    if len(points) < 2:
        raise ValueError("路线至少需要两个坐标。")
    track_pace = is_track_route(route_file)
    if track_pace:
        speed = None
        pace = f"基准配速 {track_pace_label()}"
    else:
        speed = float(config.config.v)
        if not math.isfinite(speed) or not 0 < speed < 60:
            raise ValueError("速度必须大于 0 且小于 60 m/s。")
        pace = f"速度约 {speed} m/s"
    device = await init.init()
    image_dir = Path(getattr(config.config, "imageDir", "DeveloperDiskImage"))
    async with open_location_session(device, image_dir=image_dir) as session:
        print(f"路线：{route_file}，{pace}", flush=True)
        await simulate(session, points, speed, track_pace=track_pace)


async def wait_for_stop(stop: asyncio.Event) -> None:
    while not stop.is_set():
        if stop_requested():
            stop.set()
            return
        try:
            await asyncio.wait_for(stop.wait(), timeout=0.25)
        except TimeoutError:
            pass


async def async_main() -> int:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    previous = {}
    for sig in (signal.SIGINT, signal.SIGTERM):
        previous[sig] = signal.signal(sig, lambda *_: loop.call_soon_threadsafe(stop.set))
    worker = asyncio.create_task(run_session())
    monitor = asyncio.create_task(wait_for_stop(stop))
    try:
        done, _ = await asyncio.wait((worker, monitor), return_when=asyncio.FIRST_COMPLETED)
        if monitor in done and not worker.done():
            # Cancel once only; its finally blocks retain time to clear the device.
            worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass
        status("stopped", "已停止，定位连接已关闭。")
        return 0
    except Exception as exc:
        logging.exception("定位运行失败")
        status("error", f"定位失败：{type(exc).__name__}: {exc}")
        return 1
    finally:
        monitor.cancel()
        await asyncio.gather(monitor, return_exceptions=True)
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, previous[sig])


def main() -> int:
    debug = os.environ.get("DEBUG", "").lower() not in ("", "0", "false")
    coloredlogs.install(level=logging.DEBUG if debug else logging.INFO)
    for name in ("quic", "asyncio", "zeroconf", "parso", "urllib3"):
        logging.getLogger(name).setLevel(logging.DEBUG if debug else logging.WARNING)
    try:
        check_environment()
        return asyncio.run(async_main())
    except Exception as exc:
        logging.exception("启动失败")
        status("error", f"启动失败：{exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
