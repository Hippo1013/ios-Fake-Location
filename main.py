import _thread
import asyncio
import logging
import os
import signal
import threading
import time
from pathlib import Path

import coloredlogs

import config
import run
from driver import location
from init import init, route, tunnel
from pymobiledevice3.remote.remote_service_discovery import RemoteServiceDiscoveryService
from pymobiledevice3.services.dvt.dvt_secure_socket_proxy import DvtSecureSocketProxyService


debug = os.environ.get("DEBUG", "").lower() not in ("", "0", "false")


coloredlogs.install(level=logging.INFO)
logging.getLogger("quic").setLevel(logging.DEBUG if debug else logging.WARNING)
logging.getLogger("asyncio").setLevel(logging.DEBUG if debug else logging.WARNING)
logging.getLogger("zeroconf").setLevel(logging.DEBUG if debug else logging.WARNING)
logging.getLogger("parso.cache").setLevel(logging.DEBUG if debug else logging.WARNING)
logging.getLogger("parso.cache.pickle").setLevel(logging.DEBUG if debug else logging.WARNING)
logging.getLogger("parso.python.diff").setLevel(logging.DEBUG if debug else logging.WARNING)
logging.getLogger("humanfriendly.prompts").setLevel(logging.DEBUG if debug else logging.WARNING)
logging.getLogger("blib2to3.pgen2.driver").setLevel(logging.DEBUG if debug else logging.WARNING)
logging.getLogger("urllib3.connectionpool").setLevel(logging.DEBUG if debug else logging.WARNING)


def start_desktop_stop_monitor(logger: logging.Logger) -> None:
    stop_path_value = os.environ.get("REALRUN_STOP_PATH")
    if not stop_path_value:
        return

    stop_path = Path(stop_path_value)

    def monitor_stop_request() -> None:
        while True:
            if stop_path.exists():
                logger.info("Stop requested from desktop app")
                _thread.interrupt_main()
                return
            time.sleep(0.5)

    threading.Thread(target=monitor_stop_request, daemon=True).start()


def main():
    logger = logging.getLogger(__name__)
    coloredlogs.install(level=logging.DEBUG if debug else logging.INFO)
    logger.setLevel(logging.DEBUG if debug else logging.INFO)
    start_desktop_stop_monitor(logger)

    device_version = init.init()
    logger.info("init done")

    tunnel_handle = None
    if os.environ.get("REALRUN_STOP_PATH"):
        original_sigint_handler = signal.getsignal(signal.SIGINT)
    else:
        original_sigint_handler = signal.signal(signal.SIGINT, signal.SIG_IGN)

    try:
        logger.info("starting tunnel")
        tunnel_handle, address, port = tunnel.tunnel(device_version)
        logger.info("tunnel started")
        logger.debug(f"tunnel address: {address}, port: {port}")

        loc = route.get_route()
        logger.info(f"got route from {config.config.routeConfig}")

        rsd = RemoteServiceDiscoveryService((address, port))
        asyncio.run(rsd.connect())
        try:
            with DvtSecureSocketProxyService(rsd) as dvt:
                try:
                    print(f"Simulation started at about {config.config.v} m/s")
                    print("The route will loop until you press Ctrl+C")
                    print("Do not close the terminal directly or cleanup may not run")
                    run.run(dvt, loc, config.config.v)
                except KeyboardInterrupt:
                    logger.debug("get KeyboardInterrupt (inner)")
                finally:
                    if tunnel_handle is not None:
                        logger.debug(f"Is tunnel alive? {tunnel_handle.is_alive()}")
                    logger.debug("Start to clear location")
                    location.clear_location(dvt)
                    logger.info("Location cleared")
        finally:
            try:
                asyncio.run(rsd.close())
            except RuntimeError as exc:
                logger.debug(f"RSD close skipped: {exc}")

    except KeyboardInterrupt:
        logger.debug("get KeyboardInterrupt (outer)")
    finally:
        signal.signal(signal.SIGINT, original_sigint_handler)
        if tunnel_handle is not None:
            logger.debug(f"Is tunnel alive? {tunnel_handle.is_alive()}")
            logger.debug("terminating tunnel process")
            tunnel_handle.terminate()
            logger.info("tunnel process terminated")
        print("Bye")


if __name__ == "__main__":
    main()
