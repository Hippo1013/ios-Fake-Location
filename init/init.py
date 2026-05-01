import ctypes
import os
import sys

from packaging.version import InvalidVersion, Version

from driver import connect


def _parse_version(version_text: str) -> Version:
    try:
        return Version(version_text)
    except InvalidVersion:
        return Version(version_text.split()[0])


def init():
    # check if root on mac or Administrator on windows
    if sys.platform == "win32":
        if not ctypes.windll.shell32.IsUserAnAdmin():
            print("Please run this program as Administrator.")
            sys.exit(1)
    elif sys.platform == "darwin":
        if os.geteuid() != 0:
            print("Please run this program with root privileges.")
            sys.exit(1)
    else:
        print("Only macOS and Windows are supported.")
        sys.exit(1)

    try:
        lockdown = connect.get_usbmux_lockdownclient()
    except connect.DeviceNotReadyError as exc:
        print(exc)
        sys.exit(1)

    version = connect.get_version(lockdown)
    print(f"Your system version is {version}")
    if _parse_version(version) < Version("17.0"):
        print("Only iOS/iPadOS 17 or newer is supported.")
        sys.exit(1)

    developer_mode_status = connect.get_developer_mode_status(lockdown)
    if not developer_mode_status:
        connect.reveal_developer_mode(lockdown)
        print("Developer Mode is not enabled. Turn it on in Settings, reboot the device, unlock it, then run the program again.")
        sys.exit(1)

    return version
