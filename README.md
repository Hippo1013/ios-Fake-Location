<p align="center">
  <img src="assets/app_icon.png" width="112" alt="Fake Location 图标">
</p>

<h1 align="center">Fake Location</h1>

<p align="center">
  在电脑上选一条路线，让 iPhone 或 iPad 沿着它移动。<br>
  支持 Windows 和 macOS，可预览路线、查看模拟轨迹、设置普通路线速度或使用操场分公里配速。
</p>

<p align="center">
  <strong><a href="https://github.com/Hippo1013/ios-Fake-Location/releases/latest/download/FakeLocation-Windows-x64.zip">下载 Windows x64 版</a></strong>
  &nbsp; · &nbsp;
  <strong><a href="https://github.com/Hippo1013/ios-Fake-Location/releases/latest/download/FakeLocation-macOS-arm64.zip">下载 macOS Apple 芯片版</a></strong>
  &nbsp; · &nbsp;
  <a href="https://github.com/Hippo1013/ios-Fake-Location/releases/latest">版本说明与文件校验</a>
</p>

<p align="center">
  <img src="docs/screenshot.png" width="920" alt="macOS 界面，左侧为路线列表，右侧为路线设置、实时地图和运行日志">
</p>

## 首次安装

两端都需要 Miniconda 或 Anaconda。解压桌面包后，安装脚本会创建或更新名为 `RealRun` 的 Python 3.11 环境。应用启动定位时仍会用到这个环境，请保留它。

### Windows x64

1. 安装 Apple Devices（苹果设备）或 iTunes，确认电脑能识别手机。
2. 完整解压 Windows 桌面包。在 Anaconda Prompt 中进入包含 `setup_realrun_windows.cmd` 的目录，运行 `setup_realrun_windows.cmd`。
3. 打开 `dist\FakeLocation\FakeLocation.exe`。保留同目录下的 `_internal` 文件夹。

### macOS（Apple 芯片）

1. 解压 macOS 桌面包，在包含 `setup_realrun_macos.sh` 的文件夹中打开终端。
2. 运行 `zsh setup_realrun_macos.sh`，等待安装完成。
3. 将 `FakeLocation.app` 拖到“应用程序”并打开。

此包未经 Apple 公证。如果系统阻止打开，或你使用的是 Intel Mac，可下载下方的 macOS 源码，在源码目录运行安装脚本后执行 `zsh start_desktop_app.command`。Intel Mac 兼容性尚未实测。

## 设备连接与使用

1. 用 USB 连接一台已解锁的设备，在手机上确认信任电脑。iOS 16 及以上需开启开发者模式。首次准备开发者镜像需要联网。
2. 选择路线，在地图上确认起点。普通路线使用 `config.yaml` 中的速度，ZJG、HN 和 YQ 三条操场路线按公里配速运行。
3. 点击 **启动虚拟定位**，查看运行日志。地图显示最近一次成功发送的模拟坐标，实际定位效果请在手机上确认。
4. 结束时点击 **停止**，等待清理完成后再拔线。若连接中断且手机仍显示模拟位置，可重新连接并重试，必要时重启设备。

iOS 17.0–17.3 在 Windows 上可能还需要电脑和手机处于支持 Bonjour 设备发现的同一局域网。具体兼容性和地图设置见对应平台文档。

## 源码与开发文档

| 平台 | 开发分支 | 源码下载 | 使用与构建 | 路线说明 |
| --- | --- | --- | --- | --- |
| Windows | [windows](https://github.com/Hippo1013/ios-Fake-Location/tree/windows) | [ZIP](https://github.com/Hippo1013/ios-Fake-Location/archive/refs/heads/windows.zip) | [Windows 文档](https://github.com/Hippo1013/ios-Fake-Location/blob/windows/README.md) | [路线与配速](https://github.com/Hippo1013/ios-Fake-Location/blob/windows/docs/routes.md) |
| macOS | [macos](https://github.com/Hippo1013/ios-Fake-Location/tree/macos) | [ZIP](https://github.com/Hippo1013/ios-Fake-Location/archive/refs/heads/macos.zip) | [macOS 文档](https://github.com/Hippo1013/ios-Fake-Location/blob/macos/README.md) | [路线与配速](https://github.com/Hippo1013/ios-Fake-Location/blob/macos/docs/routes.md) |

默认分支 `main` 维护项目首页。开发时请切换到对应的平台分支。推送到 `windows` 会触发 [Windows 自动测试与打包](https://github.com/Hippo1013/ios-Fake-Location/actions?query=branch%3Awindows)。macOS 可在源码目录执行 `zsh build_desktop_app_macos.sh` 构建。

## 项目来源与许可

本项目基于 [iOSRealRun-cli-17](https://github.com/iOSRealRun/iOSRealRun-cli-17) 开发，沿用 [MPL-2.0 许可证](LICENSE)。原命令行版本保存在 [legacy-cli](https://github.com/Hippo1013/ios-Fake-Location/tree/legacy-cli) 标签中。
