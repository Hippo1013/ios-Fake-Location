import asyncio

from pymobiledevice3.exceptions import (
    ConnectionFailedToUsbmuxdError, NoDeviceConnectedError, NotPairedError, PairingDialogResponsePendingError,
    PasswordRequiredError,
)
from pymobiledevice3.lockdown import create_using_usbmux
from pymobiledevice3.usbmux import list_devices

from util.runtime import status


async def get_usbmux_lockdownclient():
    """Wait cancellably for one trusted, unlocked USB device."""
    previous_message = None
    while True:
        lockdown = None
        ready = False
        try:
            devices = await list_devices()
            devices = [device for device in devices if device.connection_type == "USB"]
            if len(devices) > 1:
                raise RuntimeError("检测到多台 USB 设备，请只连接一台 iPhone 或 iPad。")
            if not devices:
                raise NoDeviceConnectedError()
            lockdown = await asyncio.wait_for(
                create_using_usbmux(serial=devices[0].serial, connection_type="USB", pair_timeout=5),
                timeout=15,
            )
            if not lockdown.all_values.get("PasswordProtected"):
                ready = True
                return lockdown
            message = "设备已连接，请解锁并保持在主屏幕。"
        except ConnectionFailedToUsbmuxdError as exc:
            raise RuntimeError(
                "无法连接 Apple Mobile Device Service。请安装 Apple Devices 或 iTunes，"
                "确认服务已启动并能识别手机，再重新启动定位。"
            ) from exc
        except NoDeviceConnectedError:
            message = "等待 USB 设备：请连接并解锁 iPhone 或 iPad。"
        except (NotPairedError, PairingDialogResponsePendingError):
            message = "等待信任确认：请在手机上点击“信任此电脑”。"
        except PasswordRequiredError:
            message = "设备已锁定，请解锁后重试。"
        except TimeoutError:
            message = "设备连接超时，请检查 USB 连接、解锁和信任状态。"
        finally:
            if lockdown is not None and not ready:
                await lockdown.close()
        if message != previous_message:
            status("waiting", message)
            previous_message = message
        await asyncio.sleep(2)
