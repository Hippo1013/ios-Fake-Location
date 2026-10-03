import asyncio
from pathlib import Path

from packaging.version import Version
from pymobiledevice3.exceptions import AlreadyMountedError, DeveloperDiskImageNotFoundError
from pymobiledevice3.services.mobile_image_mounter import (
    DeveloperDiskImageMounter, MobileImageMounterService, auto_mount, image_type_for_device,
)

from util.runtime import status


def find_legacy_image(image_dir: Path | None, product_version: str):
    if image_dir is None:
        return None
    version = Version(product_version)
    for folder in (image_dir / f"{version.major}.{version.minor}", image_dir):
        image = folder / "DeveloperDiskImage.dmg"
        signature = folder / "DeveloperDiskImage.dmg.signature"
        if image.is_file() and signature.is_file():
            return image, signature
        if image.exists() or signature.exists():
            raise RuntimeError(f"开发者镜像文件不完整，请同时提供镜像和签名：{folder}")
    return None


async def ensure_developer_image(provider, image_dir: Path | None = None) -> None:
    async with MobileImageMounterService(provider) as mounter:
        if await mounter.is_image_mounted(image_type_for_device(provider)):
            status("image", "开发者镜像已就绪。")
            return
    status("image", "正在下载并准备开发者镜像，首次使用可能需要几分钟……")
    try:
        local_image = (
            find_legacy_image(image_dir, provider.product_version)
            if Version(provider.product_version) < Version("17.0") else None
        )
        if local_image:
            async with DeveloperDiskImageMounter(provider) as mounter:
                await asyncio.wait_for(mounter.mount(*local_image), timeout=300)
        else:
            await asyncio.wait_for(auto_mount(provider), timeout=300)
    except AlreadyMountedError:
        pass
    except DeveloperDiskImageNotFoundError as exc:
        raise RuntimeError(
            f"未找到 iOS {provider.product_version} 对应的开发者镜像。"
            "请在 config.yaml 的 imageDir 目录提供匹配的 DeveloperDiskImage.dmg 和 .dmg.signature。"
        ) from exc
    except TimeoutError as exc:
        raise RuntimeError("开发者镜像准备超时，请检查网络和 USB 连接后重试。") from exc
    async with MobileImageMounterService(provider) as mounter:
        if not await mounter.is_image_mounted(image_type_for_device(provider)):
            raise RuntimeError("开发者镜像准备后仍不可用，请检查网络并重试。")
    status("image", "开发者镜像已就绪。")
