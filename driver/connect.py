import os
import time
from pathlib import Path

from pymobiledevice3.exceptions import NoDeviceConnectedError, NotPairedError, PairingDialogResponsePendingError
from pymobiledevice3.lockdown import LockdownClient, create_using_usbmux
from pymobiledevice3.services.amfi import AmfiService


WAIT_RETRY_SECONDS = 2
WAIT_LOG_SECONDS = 5


def noninteractive_mode() -> bool:
    return os.environ.get("REALRUN_NONINTERACTIVE", "").lower() in ("1", "true", "yes")


def stop_requested() -> bool:
    stop_path = os.environ.get("REALRUN_STOP_PATH")
    return bool(stop_path and Path(stop_path).exists())


def wait_in_noninteractive_mode(message: str, last_message_time: float) -> float:
    if stop_requested():
        raise KeyboardInterrupt

    now = time.monotonic()
    if now - last_message_time >= WAIT_LOG_SECONDS:
        print(message, flush=True)
        last_message_time = now
    time.sleep(WAIT_RETRY_SECONDS)
    return last_message_time


def get_usbmux_lockdownclient():
    last_no_device_message = 0.0
    last_trust_message = 0.0
    while True:
        try:
            lockdown = create_using_usbmux()
        except NoDeviceConnectedError:
            if noninteractive_mode():
                last_no_device_message = wait_in_noninteractive_mode(
                    "No iPhone or iPad detected. Connect one unlocked trusted device; waiting...",
                    last_no_device_message,
                )
                continue
            print("Connect the device, then press Enter...")
            input()
        except (NotPairedError, PairingDialogResponsePendingError):
            if noninteractive_mode():
                last_trust_message = wait_in_noninteractive_mode(
                    "Trust prompt pending. Tap Trust on the device and keep it unlocked; waiting...",
                    last_trust_message,
                )
                continue
            print("Tap Trust on the device, then press Enter...")
            input()
        else:
            break

    last_locked_message = 0.0
    while True:
        try:
            lockdown = create_using_usbmux()
        except NoDeviceConnectedError:
            if noninteractive_mode():
                last_no_device_message = wait_in_noninteractive_mode(
                    "Device disconnected. Connect one unlocked trusted iPhone or iPad; waiting...",
                    last_no_device_message,
                )
                continue
            print("Connect the device, then press Enter...")
            input()
            continue
        except (NotPairedError, PairingDialogResponsePendingError):
            if noninteractive_mode():
                last_trust_message = wait_in_noninteractive_mode(
                    "Trust prompt pending. Tap Trust on the device and keep it unlocked; waiting...",
                    last_trust_message,
                )
                continue
            print("Tap Trust on the device, then press Enter...")
            input()
            continue

        if lockdown.all_values.get("PasswordProtected"):
            if noninteractive_mode():
                last_locked_message = wait_in_noninteractive_mode(
                    "Device is locked. Unlock it and keep it on the home screen; waiting...",
                    last_locked_message,
                )
                continue
            print("Unlock the device, then press Enter...")
            input()
        else:
            break

    return lockdown


def get_version(lockdown: LockdownClient):
    return lockdown.all_values.get("ProductVersion")


def get_developer_mode_status(lockdown: LockdownClient):
    return lockdown.developer_mode_status


def reveal_developer_mode(lockdown: LockdownClient):
    AmfiService(lockdown).create_amfi_show_override_path_file()


def enable_developer_mode(lockdown: LockdownClient):
    AmfiService(lockdown).enable_developer_mode()
