from pymobiledevice3.exceptions import NoDeviceConnectedError
from pymobiledevice3.lockdown import LockdownClient, create_using_usbmux
from pymobiledevice3.services.amfi import AmfiService


def get_usbmux_lockdownclient():
    while True:
        try:
            lockdown = create_using_usbmux()
        except NoDeviceConnectedError:
            print("Connect the device, then press Enter...")
            input()
        else:
            break

    while True:
        lockdown = create_using_usbmux()
        if lockdown.all_values.get("PasswordProtected"):
            print("Unlock the device, then press Enter...")
            input()
        else:
            break

    return create_using_usbmux()


def get_version(lockdown: LockdownClient):
    return lockdown.all_values.get("ProductVersion")


def get_developer_mode_status(lockdown: LockdownClient):
    return lockdown.developer_mode_status


def reveal_developer_mode(lockdown: LockdownClient):
    AmfiService(lockdown).create_amfi_show_override_path_file()


def enable_developer_mode(lockdown: LockdownClient):
    AmfiService(lockdown).enable_developer_mode()
