import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import yaml
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


ENV_NAME = "RealRun"
PRIVILEGED_HELPER_PATH = Path("/usr/local/libexec/fake-location/privileged_runner")


def has_project_files(path: Path) -> bool:
    return (
        (path / "config.yaml").exists()
        and (path / "main.py").exists()
        and any(path.glob("*_route.txt"))
    )


def prepare_macos_runtime_project(bundled_dir: Path) -> Path:
    runtime_dir = Path.home() / "Library" / "Application Support" / "FakeLocation" / "project"
    runtime_dir.mkdir(parents=True, exist_ok=True)

    for dirname in ("driver", "init", "util", "assets"):
        source = bundled_dir / dirname
        if source.exists():
            shutil.copytree(source, runtime_dir / dirname, dirs_exist_ok=True)

    for file_name in ("desktop_runner.py", "main.py", "run.py", "config.py"):
        source = bundled_dir / file_name
        if source.exists():
            shutil.copy2(source, runtime_dir / file_name)

    for source in bundled_dir.glob("*_route.txt"):
        target = runtime_dir / source.name
        if not target.exists():
            shutil.copy2(source, target)

    config_source = bundled_dir / "config.yaml"
    config_target = runtime_dir / "config.yaml"
    if config_source.exists() and not config_target.exists():
        shutil.copy2(config_source, config_target)

    return runtime_dir if has_project_files(runtime_dir) else bundled_dir


def find_project_dir() -> Path:
    if not getattr(sys, "frozen", False):
        return Path(__file__).resolve().parent

    executable_dir = Path(sys.executable).resolve().parent
    bundled_dir = Path(getattr(sys, "_MEIPASS", executable_dir)).resolve()
    contents_dir = executable_dir.parent
    candidates = [
        bundled_dir,
        contents_dir / "Resources",
        contents_dir / "Frameworks",
    ]
    candidates.extend([executable_dir, *executable_dir.parents, Path.cwd()])
    seen = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if has_project_files(resolved):
            if sys.platform == "darwin":
                return prepare_macos_runtime_project(resolved)
            return resolved
    return bundled_dir


def find_runner_python() -> Path | None:
    if not getattr(sys, "frozen", False):
        return Path(sys.executable).resolve()

    candidates: list[Path] = []
    conda_prefix = os.environ.get("CONDA_PREFIX")
    if conda_prefix:
        candidates.append(Path(conda_prefix) / "bin" / "python")

    home = Path.home()
    candidates.extend([
        home / "miniconda3" / "envs" / ENV_NAME / "bin" / "python",
        home / "anaconda3" / "envs" / ENV_NAME / "bin" / "python",
        home / "miniforge3" / "envs" / ENV_NAME / "bin" / "python",
        home / "mambaforge" / "envs" / ENV_NAME / "bin" / "python",
        Path("/opt/miniconda3/envs") / ENV_NAME / "bin" / "python",
        Path("/opt/anaconda3/envs") / ENV_NAME / "bin" / "python",
    ])

    for candidate in candidates:
        if candidate.exists():
            return candidate.resolve()

    for executable in ("python3", "python"):
        python_on_path = shutil.which(executable)
        if python_on_path:
            return Path(python_on_path).resolve()
    return None


PROJECT_DIR = find_project_dir()
CONFIG_PATH = PROJECT_DIR / "config.yaml"
STATE_DIR = PROJECT_DIR / ".desktop_state"
LOG_PATH = STATE_DIR / "run.log"
STOP_PATH = STATE_DIR / "stop.request"
RUNNER_PATH = PROJECT_DIR / "desktop_runner.py"
APP_ICON_PATH = PROJECT_DIR / "assets" / "app_icon.png"
if not APP_ICON_PATH.exists():
    APP_ICON_PATH = PROJECT_DIR / "assets" / "app_icon.png"


@dataclass(frozen=True)
class RouteOption:
    file_name: str
    display_name: str


def is_admin() -> bool:
    return hasattr(os, "geteuid") and os.geteuid() == 0


def applescript_string(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def privileged_helper_args() -> list[str]:
    return [
        str(PRIVILEGED_HELPER_PATH),
        "--project-dir",
        str(PROJECT_DIR),
        "--env-name",
        ENV_NAME,
        "--log-path",
        str(LOG_PATH),
        "--stop-path",
        str(STOP_PATH),
    ]


def try_launch_passwordless_helper(cwd: Path) -> bool:
    if not PRIVILEGED_HELPER_PATH.exists():
        return False

    helper_args = privileged_helper_args()
    try:
        check = subprocess.run(
            ["sudo", "-n", "-l", *helper_args],
            cwd=str(cwd),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    if check.returncode != 0:
        return False

    subprocess.Popen(["sudo", "-n", *helper_args], cwd=str(cwd), start_new_session=True)
    return True


def launch_elevated_runner(args: list[str], cwd: Path) -> None:
    if is_admin():
        subprocess.Popen(args, cwd=str(cwd), start_new_session=True)
        return

    if try_launch_passwordless_helper(cwd):
        return

    command = " ".join(shlex.quote(arg) for arg in args)
    script = f"do shell script {applescript_string(command)} with administrator privileges"
    subprocess.Popen(["osascript", "-e", script], cwd=str(cwd))


def read_config() -> dict:
    with CONFIG_PATH.open("r", encoding="utf-8-sig") as config_file:
        return yaml.safe_load(config_file) or {}


def write_config(config: dict) -> None:
    route_file = config.get("routeConfig")
    if not route_file:
        with CONFIG_PATH.open("w", encoding="utf-8", newline="\n") as config_file:
            yaml.safe_dump(config, config_file, allow_unicode=True, sort_keys=False)
        return

    content = CONFIG_PATH.read_text(encoding="utf-8-sig")
    updated = re.sub(
        r'(?m)^routeConfig:\s*.*$',
        f'routeConfig: "{route_file}"',
        content,
    )
    if updated == content and "routeConfig:" not in content:
        updated = content.rstrip() + f'\nrouteConfig: "{route_file}"\n'
    CONFIG_PATH.write_text(updated, encoding="utf-8", newline="\n")


def route_display_name(file_name: str) -> str:
    stem = Path(file_name).stem
    if stem.endswith("_route"):
        stem = stem[:-6]
    return re.sub(r"(?<!^)(?=[A-Z])", " ", stem).strip() or file_name


def scan_routes() -> list[RouteOption]:
    routes = []
    for route_path in sorted(PROJECT_DIR.glob("*_route.txt")):
        routes.append(RouteOption(
            file_name=route_path.name,
            display_name=route_display_name(route_path.name),
        ))
    return routes


class DesktopLauncher(QMainWindow):
    def __init__(self):
        super().__init__()
        self.routes = scan_routes()
        self.config = read_config()
        self.log_offset = 0
        self.running = False
        self.last_start_time = 0.0

        self.setWindowTitle("Fake Location")
        if APP_ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(APP_ICON_PATH)))
        self.resize(1080, 720)
        self.setMinimumSize(920, 620)

        STATE_DIR.mkdir(exist_ok=True)
        self.build_ui()
        self.apply_styles()
        self.refresh_from_config()

        self.log_timer = QTimer(self)
        self.log_timer.setInterval(700)
        self.log_timer.timeout.connect(self.refresh_log)
        self.log_timer.start()

        self.status_timer = QTimer(self)
        self.status_timer.setInterval(1500)
        self.status_timer.timeout.connect(self.refresh_run_state)
        self.status_timer.start()

    def build_ui(self) -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)

        header = QHBoxLayout()
        title_block = QVBoxLayout()
        title = QLabel("Fake Location")
        title.setObjectName("title")
        subtitle = QLabel("选择路线，启动虚拟定位，并在这里查看运行日志。")
        subtitle.setObjectName("subtitle")
        title_block.addWidget(title)
        title_block.addWidget(subtitle)
        header.addLayout(title_block)
        header.addStretch()

        self.admin_badge = QLabel()
        self.admin_badge.setObjectName("badge")
        header.addWidget(self.admin_badge)
        layout.addLayout(header)

        grid = QGridLayout()
        grid.setSpacing(16)

        route_card = self.make_card()
        route_layout = QVBoxLayout(route_card)
        route_layout.setSpacing(12)
        route_title = QLabel("目的地")
        route_title.setObjectName("cardTitle")
        self.route_combo = QComboBox()
        self.route_combo.setMinimumHeight(42)
        for route in self.routes:
            self.route_combo.addItem(route.display_name, route.file_name)
        self.route_combo.currentIndexChanged.connect(self.update_route_preview)
        self.route_preview = QLabel()
        self.route_preview.setObjectName("muted")
        route_layout.addWidget(route_title)
        route_layout.addWidget(self.route_combo)
        route_layout.addWidget(self.route_preview)
        grid.addWidget(route_card, 0, 0)

        config_card = self.make_card()
        config_layout = QVBoxLayout(config_card)
        config_layout.setSpacing(10)
        config_title = QLabel("当前配置")
        config_title.setObjectName("cardTitle")
        self.config_summary = QLabel()
        self.config_summary.setObjectName("configSummary")
        self.config_summary.setWordWrap(True)
        config_layout.addWidget(config_title)
        config_layout.addWidget(self.config_summary)
        grid.addWidget(config_card, 0, 1)

        action_card = self.make_card()
        action_layout = QVBoxLayout(action_card)
        action_layout.setSpacing(14)
        action_title = QLabel("运行控制")
        action_title.setObjectName("cardTitle")
        self.state_label = QLabel()
        self.state_label.setObjectName("stateLabel")
        buttons = QHBoxLayout()
        self.start_button = QPushButton("启动虚拟定位")
        self.start_button.setObjectName("primaryButton")
        self.start_button.clicked.connect(self.start_location)
        self.stop_button = QPushButton("停止")
        self.stop_button.setObjectName("dangerButton")
        self.stop_button.clicked.connect(self.stop_location)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.stop_button)
        action_layout.addWidget(action_title)
        action_layout.addWidget(self.state_label)
        action_layout.addLayout(buttons)
        grid.addWidget(action_card, 0, 2)

        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 2)
        grid.setColumnStretch(2, 2)
        layout.addLayout(grid)

        log_header = QHBoxLayout()
        log_title = QLabel("运行日志")
        log_title.setObjectName("sectionTitle")
        self.clear_log_button = QPushButton("清空日志")
        self.clear_log_button.clicked.connect(self.clear_log)
        log_header.addWidget(log_title)
        log_header.addStretch()
        log_header.addWidget(self.clear_log_button)
        layout.addLayout(log_header)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.log_view, stretch=1)

        self.setCentralWidget(root)

    def make_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        card.setFrameShape(QFrame.Shape.NoFrame)
        return card

    def apply_styles(self) -> None:
        log_font_family = "Menlo" if sys.platform == "darwin" else 'Consolas, "Cascadia Mono", monospace'
        stylesheet = """
            QMainWindow {
                background: #eef3f7;
            }
            QLabel#title {
                color: #12212f;
                font-size: 34px;
                font-weight: 800;
            }
            QLabel#subtitle, QLabel#muted {
                color: #647586;
                font-size: 14px;
            }
            QLabel#badge {
                color: #155e38;
                background: #dff5e8;
                border: 1px solid #a9dfbf;
                border-radius: 6px;
                padding: 8px 12px;
                font-weight: 700;
            }
            QFrame#card {
                background: #ffffff;
                border: 1px solid #d9e2ea;
                border-radius: 8px;
            }
            QLabel#cardTitle, QLabel#sectionTitle {
                color: #182735;
                font-size: 16px;
                font-weight: 800;
            }
            QLabel#configSummary, QLabel#stateLabel {
                color: #223548;
                font-size: 14px;
                line-height: 1.35;
            }
            QComboBox {
                color: #12212f;
                background: #f8fbfd;
                border: 1px solid #c6d3df;
                border-radius: 6px;
                padding: 8px 10px;
                font-size: 14px;
            }
            QPushButton {
                border-radius: 6px;
                padding: 10px 16px;
                font-size: 14px;
                font-weight: 700;
                border: 1px solid #c6d3df;
                color: #172635;
                background: #ffffff;
            }
            QPushButton#primaryButton {
                color: white;
                background: #176c8f;
                border-color: #176c8f;
            }
            QPushButton#dangerButton {
                color: #8a1f1f;
                background: #fff3f3;
                border-color: #efb6b6;
            }
            QPushButton:disabled {
                color: #8b98a5;
                background: #e8edf2;
                border-color: #d4dde5;
            }
            QPlainTextEdit {
                color: #dce7ef;
                background: #182330;
                border: 1px solid #0f1721;
                border-radius: 8px;
                padding: 12px;
                font-family: __LOG_FONT_FAMILY__;
                font-size: 12px;
            }
        """
        self.setStyleSheet(stylesheet.replace("__LOG_FONT_FAMILY__", log_font_family))
        self.log_view.setFont(QFont("Menlo" if sys.platform == "darwin" else "Consolas", 10))

    def refresh_from_config(self) -> None:
        current_route = self.config.get("routeConfig", "")
        index = self.route_combo.findData(current_route)
        if index >= 0:
            self.route_combo.setCurrentIndex(index)
        self.update_route_preview()
        self.refresh_run_state()

    def update_route_preview(self) -> None:
        route_file = self.selected_route()
        route_path = PROJECT_DIR / route_file if route_file else None
        speed = self.config.get("v", "?")
        self.route_preview.setText(f"文件: {route_file or '未选择'}")
        self.config_summary.setText(
            f"速度: {speed} m/s\n"
            f"路线: {route_file or '未选择'}\n"
            f"配置: {CONFIG_PATH}"
        )
        self.start_button.setEnabled(bool(route_path and route_path.exists()) and not self.running)

    def selected_route(self) -> str:
        return self.route_combo.currentData() or ""

    def save_selected_route(self) -> None:
        route_file = self.selected_route()
        if not route_file:
            raise RuntimeError("未选择路线")
        self.config = read_config()
        self.config["routeConfig"] = route_file
        write_config(self.config)
        self.update_route_preview()

    def start_location(self) -> None:
        if not self.routes:
            QMessageBox.warning(self, "没有路线", "项目目录中没有找到 *_route.txt 文件。")
            return
        if not RUNNER_PATH.exists():
            QMessageBox.critical(self, "启动失败", f"没有找到后台启动脚本:\n{RUNNER_PATH}")
            return

        runner_python = find_runner_python()
        if runner_python is None:
            QMessageBox.critical(
                self,
                "启动失败",
                f"没有找到可用的 Python。请确认 {ENV_NAME} 环境存在，或从 Anaconda Prompt 启动本程序。",
            )
            return

        self.save_selected_route()
        STOP_PATH.unlink(missing_ok=True)
        LOG_PATH.parent.mkdir(exist_ok=True)
        LOG_PATH.write_text("", encoding="utf-8")
        self.log_offset = 0

        args = [
            str(runner_python),
            str(RUNNER_PATH),
            "--project-dir",
            str(PROJECT_DIR),
            "--env-name",
            ENV_NAME,
            "--log-path",
            str(LOG_PATH),
            "--stop-path",
            str(STOP_PATH),
        ]

        try:
            launch_elevated_runner(args, PROJECT_DIR)
        except Exception as exc:
            QMessageBox.critical(self, "启动失败", f"无法启动管理员运行进程:\n{exc}")
            self.running = False
            self.refresh_run_state()
            return

        self.running = True
        self.last_start_time = time.time()
        self.refresh_run_state()
        self.append_log("已请求启动管理员运行进程。\n")

    def stop_location(self) -> None:
        STOP_PATH.parent.mkdir(exist_ok=True)
        STOP_PATH.write_text("stop", encoding="utf-8")
        self.append_log("\n已请求停止。请等待定位清理完成。\n")
        self.refresh_run_state()

    def refresh_run_state(self) -> None:
        log_exists = LOG_PATH.exists()
        log_text = ""
        if log_exists:
            try:
                log_text = LOG_PATH.read_text(encoding="utf-8", errors="replace")[-2000:]
            except OSError:
                log_text = ""

        exited = "=== Desktop runner exited with code" in log_text
        started = "=== Desktop runner started" in log_text
        if self.running and exited:
            self.running = False
        if self.running and not started and time.time() - self.last_start_time > 20:
            self.running = False

        if self.running:
            state = "运行中。需要停止时请点击停止按钮，不要直接关闭管理员窗口。"
        elif log_exists and exited:
            state = "已退出。可以重新选择路线并启动。"
        elif log_exists and not started and self.last_start_time:
            state = "未检测到管理员进程。可能取消了 macOS 管理员授权，或启动被系统拦截。"
        else:
            state = "待启动。请连接并解锁设备，确认已信任此电脑。"

        self.state_label.setText(state)
        if is_admin():
            badge_text = "管理员模式"
        else:
            badge_text = "普通模式 · 启动时请求 macOS 管理员权限"
        self.admin_badge.setText(badge_text)
        self.start_button.setEnabled(bool(self.selected_route()) and not self.running)
        self.stop_button.setEnabled(self.running or (not STOP_PATH.exists() and log_exists and not exited))

    def refresh_log(self) -> None:
        if not LOG_PATH.exists():
            return
        try:
            size = LOG_PATH.stat().st_size
            if size < self.log_offset:
                self.log_offset = 0
            with LOG_PATH.open("r", encoding="utf-8", errors="replace") as log_file:
                log_file.seek(self.log_offset)
                chunk = log_file.read()
                self.log_offset = log_file.tell()
        except OSError:
            return

        if chunk:
            self.append_log(chunk)

    def append_log(self, text: str) -> None:
        self.log_view.moveCursor(QTextCursor.MoveOperation.End)
        self.log_view.insertPlainText(text)
        self.log_view.moveCursor(QTextCursor.MoveOperation.End)

    def clear_log(self) -> None:
        self.log_view.clear()
        self.log_offset = 0
        if LOG_PATH.exists() and not self.running:
            LOG_PATH.write_text("", encoding="utf-8")


def main() -> int:
    app = QApplication(sys.argv)
    if APP_ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(APP_ICON_PATH)))
    app.setStyle("Fusion")
    palette = app.palette()
    palette.setColor(palette.ColorRole.Highlight, QColor("#176c8f"))
    app.setPalette(palette)
    window = DesktopLauncher()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
