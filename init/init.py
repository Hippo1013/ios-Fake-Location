import sys
from dataclasses import dataclass

from driver import connect
from util.runtime import status


@dataclass(frozen=True)
class Device:
    udid: str
    product_version: str
    product_type: str


async def init() -> Device:
    if sys.platform != "darwin":
        raise RuntimeError("此分支仅支持 macOS。")
    status("waiting", "正在识别 USB 设备……")
    async with await connect.get_usbmux_lockdownclient() as lockdown:
        device = Device(lockdown.udid, lockdown.product_version, lockdown.product_type)
        status("checking", f"已连接 {device.product_type} / iOS {device.product_version}")
        # iOS 15 and earlier have no Developer Mode switch or status service.
        if lockdown.has_developer_mode and not await lockdown.get_developer_mode_status():
            raise RuntimeError(
                "开发者模式未开启。请在“设置 → 隐私与安全性 → 开发者模式”开启，"
                "按提示重启并确认，然后重新启动定位。"
            )
        return device
