"""Check the worker interpreter against the shipped dependency contract."""
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from packaging.requirements import Requirement


def check_environment() -> None:
    if sys.version_info[:2] != (3, 11):
        raise RuntimeError("请使用 RealRun 环境的 Python 3.11，并运行 setup_realrun_windows.cmd。")
    requirements = Path(__file__).resolve().parents[1] / "requirements.txt"
    for line in requirements.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        requirement = Requirement(line)
        if requirement.name != "pymobiledevice3":
            continue
        try:
            installed = version(requirement.name)
        except PackageNotFoundError:
            installed = "未安装"
        if installed == "未安装" or installed not in requirement.specifier:
            raise RuntimeError(
                f"定位依赖不匹配：需要 {requirement}，当前为 {installed}。"
                "请运行 setup_realrun_windows.cmd 更新 RealRun 环境。"
            )
        return
    raise RuntimeError("requirements.txt 缺少 pymobiledevice3 版本声明。")
