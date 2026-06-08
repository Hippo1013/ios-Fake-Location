import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

import yaml
from PySide6.QtCore import QTimer, Qt, QUrl
from PySide6.QtGui import QColor, QFont, QIcon, QTextCursor
from PySide6.QtWebEngineWidgets import QWebEngineView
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
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from run import bd09Towgs84
from util import route as route_utils


ENV_NAME = "RealRun"
PRIVILEGED_HELPER_PATH = Path("/usr/local/libexec/fake-location/privileged_runner")
MAP_REFRESH_INTERVAL_SECONDS = 8.0
MAP_RECENTER_EDGE_FRACTION = 0.38
MAP_ZOOM = 16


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
LOCATION_PATH = STATE_DIR / "current_location.json"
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
    if stem.isupper():
        return stem
    return re.sub(r"(?<!^)(?=[A-Z])", " ", stem).strip() or file_name


def scan_routes() -> list[RouteOption]:
    routes = []
    for route_path in sorted(PROJECT_DIR.glob("*_route.txt")):
        routes.append(RouteOption(
            file_name=route_path.name,
            display_name=route_display_name(route_path.name),
        ))
    return routes


class AppleMapPanel(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("mapPanel")
        self.center_lat: float | None = None
        self.center_lng: float | None = None
        self.last_recenter_time = 0.0

        self.web_view = QWebEngineView(self)
        self.web_view.setObjectName("mapView")

        self.marker = QLabel(self)
        self.marker.setObjectName("mapMarker")
        self.marker.setFixedSize(24, 24)
        self.marker.hide()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.web_view.setGeometry(self.rect())
        if self.center_lat is not None and self.center_lng is not None:
            self.update_marker_geometry()

    def apple_maps_url(self, lat: float, lng: float) -> str:
        query = urlencode({
            "center": f"{lat:.7f},{lng:.7f}",
            "z": str(MAP_ZOOM),
            "map": "explore",
        })
        return f"https://maps.apple.com/frame?{query}"

    def set_center(self, lat: float, lng: float, *, force: bool = False) -> None:
        if (
            not force
            and self.center_lat is not None
            and self.center_lng is not None
            and abs(lat - self.center_lat) < 0.0000001
            and abs(lng - self.center_lng) < 0.0000001
        ):
            return

        self.center_lat = lat
        self.center_lng = lng
        self.last_recenter_time = time.time()
        self.web_view.setUrl(QUrl(self.apple_maps_url(lat, lng)))
        self.update_marker_geometry(lat, lng)

    def set_position(self, lat: float, lng: float) -> None:
        if self.center_lat is None or self.center_lng is None:
            self.set_center(lat, lng, force=True)
            return

        if self.should_recenter(lat, lng):
            self.set_center(lat, lng)
            return

        self.update_marker_geometry(lat, lng)

    def should_recenter(self, lat: float, lng: float) -> bool:
        width = max(1, self.width())
        height = max(1, self.height())
        dx, dy = self.projected_offset(lat, lng)
        near_edge = (
            abs(dx) > width * MAP_RECENTER_EDGE_FRACTION
            or abs(dy) > height * MAP_RECENTER_EDGE_FRACTION
        )
        return near_edge and time.time() - self.last_recenter_time >= MAP_REFRESH_INTERVAL_SECONDS

    def update_marker_geometry(self, lat: float | None = None, lng: float | None = None) -> None:
        if self.center_lat is None or self.center_lng is None:
            return

        if lat is None:
            lat = self.center_lat
        if lng is None:
            lng = self.center_lng

        width = max(1, self.width())
        height = max(1, self.height())
        dx, dy = self.projected_offset(lat, lng)
        marker_width = self.marker.width()
        marker_height = self.marker.height()
        x = width / 2 + dx - marker_width / 2
        y = height / 2 + dy - marker_height / 2
        x = max(8, min(width - marker_width - 8, round(x)))
        y = max(8, min(height - marker_height - 8, round(y)))
        self.marker.move(int(x), int(y))
        self.marker.show()
        self.marker.raise_()

    def projected_offset(self, lat: float, lng: float) -> tuple[float, float]:
        assert self.center_lat is not None
        assert self.center_lng is not None
        x, y = self.project(lat, lng)
        center_x, center_y = self.project(self.center_lat, self.center_lng)
        return x - center_x, y - center_y

    @staticmethod
    def project(lat: float, lng: float) -> tuple[float, float]:
        lat = max(-85.05112878, min(85.05112878, lat))
        scale = 256 * (2 ** MAP_ZOOM)
        siny = math.sin(math.radians(lat))
        siny = max(-0.9999, min(0.9999, siny))
        x = (lng + 180.0) / 360.0 * scale
        y = (0.5 - math.log((1 + siny) / (1 - siny)) / (4 * math.pi)) * scale
        return x, y


class DesktopLauncher(QMainWindow):
    def __init__(self):
        super().__init__()
        self.routes = scan_routes()
        self.config = read_config()
        self.log_offset = 0
        self.running = False
        self.last_start_time = 0.0
        self.current_location: dict | None = None
        self.last_location_mtime = 0.0

        self.setWindowTitle("Fake Location")
        if APP_ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(APP_ICON_PATH)))
        self.resize(1180, 760)
        self.setMinimumSize(980, 660)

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

        self.location_timer = QTimer(self)
        self.location_timer.setInterval(1000)
        self.location_timer.timeout.connect(self.refresh_live_location)
        self.location_timer.start()

    def build_ui(self) -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)

        header = QHBoxLayout()
        title_block = QVBoxLayout()
        title = QLabel()
        title.setText("<font color='#1e293b'>Fake</font> <font color='#8b5cf6'>Location</font>")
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
        route_card.setObjectName("routeCard")
        route_layout = QVBoxLayout(route_card)
        route_layout.setContentsMargins(18, 18, 18, 18)
        route_layout.setSpacing(12)
        route_title = QLabel()
        route_title.setText("<span style='font-style: italic; color: #2563eb; font-weight: 800;'>SELECT ROUTE</span> <span style='color: #64748b; font-weight: bold;'>/ 目的地</span>")
        route_title.setObjectName("routeTitle")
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
        config_card.setObjectName("configCard")
        config_layout = QVBoxLayout(config_card)
        config_layout.setContentsMargins(18, 18, 18, 18)
        config_layout.setSpacing(10)
        config_title = QLabel()
        config_title.setText("<span style='font-style: italic; color: #059669; font-weight: 800;'>CONFIG SUMMARY</span> <span style='color: #64748b; font-weight: bold;'>/ 当前配置</span>")
        config_title.setObjectName("configTitle")

        summary_grid = QGridLayout()
        summary_grid.setSpacing(8)
        summary_grid.setContentsMargins(0, 4, 0, 4)

        lbl_loc = QLabel("📍 Location:")
        lbl_loc.setObjectName("summaryKey")
        self.summary_loc_val = QLabel("未选择")
        self.summary_loc_val.setObjectName("summaryValue")

        lbl_speed = QLabel("⚡ Speed:")
        lbl_speed.setObjectName("summaryKey")
        self.summary_speed_val = QLabel("3.3 m/s")
        self.summary_speed_val.setObjectName("summaryValue")

        lbl_config_path = QLabel("⚙️ Config:")
        lbl_config_path.setObjectName("summaryKey")
        self.summary_path_val = QLabel(str(CONFIG_PATH.name))
        self.summary_path_val.setObjectName("summaryValue")
        self.summary_path_val.setToolTip(str(CONFIG_PATH))

        summary_grid.addWidget(lbl_loc, 0, 0)
        summary_grid.addWidget(self.summary_loc_val, 0, 1)
        summary_grid.addWidget(lbl_speed, 1, 0)
        summary_grid.addWidget(self.summary_speed_val, 1, 1)
        summary_grid.addWidget(lbl_config_path, 2, 0)
        summary_grid.addWidget(self.summary_path_val, 2, 1)

        config_layout.addWidget(config_title)
        config_layout.addLayout(summary_grid)
        grid.addWidget(config_card, 0, 1)

        action_card = self.make_card()
        action_card.setObjectName("actionCard")
        action_layout = QVBoxLayout(action_card)
        action_layout.setContentsMargins(18, 18, 18, 18)
        action_layout.setSpacing(14)
        action_title = QLabel()
        action_title.setText("<span style='font-style: italic; color: #7c3aed; font-weight: 800;'>ACTIVATE</span> <span style='color: #64748b; font-weight: bold;'>/ 运行控制</span>")
        action_title.setObjectName("actionTitle")

        state_status_layout = QHBoxLayout()
        state_status_layout.setSpacing(6)
        state_status_layout.setContentsMargins(0, 0, 0, 0)
        self.state_dot = QLabel("●")
        self.state_dot.setObjectName("stateDot")
        self.state_dot.setFixedWidth(16)
        self.state_label = QLabel()
        self.state_label.setObjectName("stateLabel")
        self.state_label.setWordWrap(True)
        state_status_layout.addWidget(self.state_dot)
        state_status_layout.addWidget(self.state_label)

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
        action_layout.addLayout(state_status_layout)
        action_layout.addLayout(buttons)
        grid.addWidget(action_card, 0, 2)

        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 2)
        grid.setColumnStretch(2, 2)
        layout.addLayout(grid)

        bottom_splitter = QSplitter(Qt.Orientation.Horizontal)
        bottom_splitter.setChildrenCollapsible(False)
        bottom_splitter.setHandleWidth(10)

        location_panel = QFrame()
        location_panel.setObjectName("locationPanel")
        location_layout = QVBoxLayout(location_panel)
        location_layout.setContentsMargins(18, 18, 18, 18)
        location_layout.setSpacing(10)

        location_header = QHBoxLayout()
        location_title = QLabel()
        location_title.setText("<span style='font-style: italic; color: #0d9488; font-weight: 800;'>CURRENT POSITION</span> <span style='color: #64748b; font-weight: bold;'>/ 实时位置</span>")
        location_title.setObjectName("locationTitle")
        location_header.addWidget(location_title)
        location_header.addStretch()
        location_layout.addLayout(location_header)

        self.map_panel = AppleMapPanel()
        self.map_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        location_layout.addWidget(self.map_panel, stretch=1)
        bottom_splitter.addWidget(location_panel)

        log_panel = QFrame()
        log_panel.setObjectName("logPanel")
        log_layout = QVBoxLayout(log_panel)
        log_layout.setContentsMargins(18, 18, 18, 18)
        log_layout.setSpacing(10)

        log_header = QHBoxLayout()
        log_title = QLabel()
        log_title.setText("<span style='font-style: italic; color: #475569; font-weight: 800;'>ACTIVITY LOG</span> <span style='color: #64748b; font-weight: bold;'>/ 运行日志</span>")
        log_title.setObjectName("logTitle")
        self.clear_log_button = QPushButton("清空日志")
        self.clear_log_button.clicked.connect(self.clear_log)
        log_header.addWidget(log_title)
        log_header.addStretch()
        log_header.addWidget(self.clear_log_button)
        log_layout.addLayout(log_header)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        log_layout.addWidget(self.log_view, stretch=1)
        bottom_splitter.addWidget(log_panel)
        bottom_splitter.setSizes([560, 560])

        layout.addWidget(bottom_splitter, stretch=1)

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
                background: qlineargradient(spread:pad, x1:0, y1:0, x2:1, y2:1, stop:0 #f5f3ff, stop:0.5 #eef2ff, stop:1 #ecfdf5);
            }
            QLabel#title {
                font-family: "Trebuchet MS", "SF Pro Display", "PingFang SC";
                font-size: 28px;
                font-weight: 900;
            }
            QLabel#subtitle {
                color: #64748b;
                font-size: 13px;
            }
            QLabel#muted {
                color: #64748b;
                font-size: 12px;
            }
            QLabel#badge {
                color: #0f766e;
                background: rgba(13, 148, 136, 0.1);
                border: 1px solid rgba(13, 148, 136, 0.2);
                border-radius: 8px;
                padding: 6px 12px;
                font-weight: 600;
                font-size: 12px;
            }
            QFrame#routeCard {
                background: rgba(255, 255, 255, 0.7);
                border: 1px solid rgba(255, 255, 255, 0.8);
                border-top-left-radius: 24px;
                border-top-right-radius: 8px;
                border-bottom-right-radius: 24px;
                border-bottom-left-radius: 8px;
            }
            QFrame#configCard {
                background: rgba(255, 255, 255, 0.7);
                border: 1px solid rgba(255, 255, 255, 0.8);
                border-top-left-radius: 8px;
                border-top-right-radius: 24px;
                border-bottom-right-radius: 8px;
                border-bottom-left-radius: 24px;
            }
            QFrame#actionCard {
                background: rgba(255, 255, 255, 0.7);
                border: 1px solid rgba(255, 255, 255, 0.8);
                border-top-left-radius: 20px;
                border-top-right-radius: 20px;
                border-bottom-right-radius: 8px;
                border-bottom-left-radius: 20px;
            }
            QFrame#locationPanel {
                background: rgba(255, 255, 255, 0.75);
                border: 1px solid rgba(255, 255, 255, 0.8);
                border-top-left-radius: 12px;
                border-top-right-radius: 12px;
                border-bottom-right-radius: 24px;
                border-bottom-left-radius: 12px;
            }
            QFrame#logPanel {
                background: rgba(255, 255, 255, 0.75);
                border: 1px solid rgba(255, 255, 255, 0.8);
                border-top-left-radius: 12px;
                border-top-right-radius: 24px;
                border-bottom-right-radius: 12px;
                border-bottom-left-radius: 12px;
            }
            QLabel#routeTitle {
                color: #2563eb;
                font-family: "Trebuchet MS", "SF Pro Display", "PingFang SC";
                font-size: 14px;
                font-weight: 900;
            }
            QLabel#configTitle {
                color: #059669;
                font-family: "Trebuchet MS", "SF Pro Display", "PingFang SC";
                font-size: 14px;
                font-weight: 900;
            }
            QLabel#actionTitle {
                color: #7c3aed;
                font-family: "Trebuchet MS", "SF Pro Display", "PingFang SC";
                font-size: 14px;
                font-weight: 900;
            }
            QLabel#locationTitle {
                color: #0d9488;
                font-family: "Trebuchet MS", "SF Pro Display", "PingFang SC";
                font-size: 14px;
                font-weight: 900;
            }
            QLabel#logTitle {
                color: #475569;
                font-family: "Trebuchet MS", "SF Pro Display", "PingFang SC";
                font-size: 14px;
                font-weight: 900;
            }
            QLabel#summaryKey {
                color: #64748b;
                font-family: "SF Pro Display", "PingFang SC";
                font-weight: 700;
                font-size: 12px;
            }
            QLabel#summaryValue {
                color: #1e293b;
                font-family: "SF Pro Display", "PingFang SC";
                font-weight: 700;
                font-size: 12px;
            }
            QLabel#stateLabel {
                color: #334155;
                font-size: 13px;
                line-height: 1.5;
            }
            QLabel#stateDot {
                font-size: 16px;
            }
            QComboBox {
                color: #1e293b;
                background: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 14px;
            }
            QComboBox:hover {
                border-color: #94a3b8;
            }
            QComboBox::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 20px;
                border-left-width: 0px;
            }
            QComboBox QAbstractItemView {
                background-color: #ffffff;
                color: #1e293b;
                selection-background-color: #e0e7ff;
                selection-color: #4338ca;
                border: 1px solid #cbd5e1;
            }
            QPushButton {
                border-radius: 8px;
                padding: 10px 16px;
                font-size: 13px;
                font-weight: 600;
                border: 1px solid #cbd5e1;
                color: #334155;
                background: #ffffff;
            }
            QPushButton:hover {
                background: #f8fafc;
                border-color: #94a3b8;
            }
            QPushButton:pressed {
                background: #f1f5f9;
            }
            QPushButton#primaryButton {
                color: #ffffff;
                background: qlineargradient(spread:pad, x1:0, y1:0, x2:1, y2:0, stop:0 #8b5cf6, stop:1 #d946ef);
                border: none;
                border-radius: 20px;
                font-size: 14px;
                font-weight: 800;
                min-height: 40px;
            }
            QPushButton#primaryButton:hover {
                background: qlineargradient(spread:pad, x1:0, y1:0, x2:1, y2:0, stop:0 #7c3aed, stop:1 #c084fc);
            }
            QPushButton#primaryButton:pressed {
                background: #6d28d9;
            }
            QPushButton#dangerButton {
                color: #ffffff;
                background: #f43f5e;
                border: none;
                border-radius: 20px;
                font-size: 14px;
                font-weight: 800;
                min-height: 40px;
            }
            QPushButton#dangerButton:hover {
                background: #fda4af;
                color: #9f1239;
            }
            QPushButton#dangerButton:pressed {
                background: #e11d48;
            }
            QPushButton:disabled {
                color: #94a3b8;
                background: #f1f5f9;
                border-color: #e2e8f0;
            }
            QPlainTextEdit {
                color: #334155;
                background: #f8fafc;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                padding: 12px;
                font-family: __LOG_FONT_FAMILY__;
                font-size: 12px;
            }
            QWebEngineView#mapView {
                border-radius: 8px;
            }
            QWidget#mapPanel {
                background: #f1f5f9;
                border-radius: 8px;
            }
            QLabel#mapMarker {
                background: #ff007a;
                border: 3px solid #ffffff;
                border-radius: 12px;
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
        self.load_selected_route_preview()

    def update_route_preview(self) -> None:
        route_file = self.selected_route()
        route_path = PROJECT_DIR / route_file if route_file else None
        speed = self.config.get("v", "?")
        self.route_preview.setText(f"文件: {route_file or '未选择'}")

        # Update structured summary values
        self.summary_loc_val.setText(route_file or "未选择")
        self.summary_speed_val.setText(f"{speed} m/s")
        self.summary_path_val.setText(str(CONFIG_PATH.name))

        self.start_button.setEnabled(bool(route_path and route_path.exists()) and not self.running)
        if hasattr(self, "map_panel") and not self.current_location:
            self.load_selected_route_preview()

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
                f"没有找到可用的 Python。请确认 {ENV_NAME} 环境存在，或从 Terminal 启动本程序。",
            )
            return

        self.save_selected_route()
        STOP_PATH.unlink(missing_ok=True)
        LOCATION_PATH.unlink(missing_ok=True)
        self.current_location = None
        self.last_location_mtime = 0.0
        LOG_PATH.parent.mkdir(exist_ok=True)
        LOG_PATH.write_text("", encoding="utf-8")
        self.log_offset = 0
        self.load_selected_route_preview()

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
            self.state_dot.setStyleSheet("color: #22c55e;")
        elif log_exists and exited:
            state = "已退出。可以重新选择路线并启动。"
            self.state_dot.setStyleSheet("color: #64748b;")
        elif log_exists and not started and self.last_start_time:
            state = "未检测到管理员进程。可能取消了 macOS 管理员授权，或启动被系统拦截。"
            self.state_dot.setStyleSheet("color: #ef4444;")
        else:
            state = "待启动。请连接并解锁设备，确认已信任此电脑。"
            self.state_dot.setStyleSheet("color: #64748b;")

        self.state_label.setText(state)
        if is_admin():
            badge_text = "管理员模式"
        else:
            badge_text = "普通模式 · 启动时请求 macOS 管理员权限"
        self.admin_badge.setText(badge_text)
        self.start_button.setEnabled(bool(self.selected_route()) and not self.running)
        self.stop_button.setEnabled(self.running or (not STOP_PATH.exists() and log_exists and not exited))

    def selected_route_preview_location(self) -> tuple[float, float] | None:
        route_file = self.selected_route()
        if not route_file:
            return None
        route_path = PROJECT_DIR / route_file
        if not route_path.exists():
            return None
        try:
            points = route_utils.parse_route(route_path.read_text(encoding="utf-8-sig"))
        except (OSError, SyntaxError, ValueError):
            return None
        if not points:
            return None
        position = bd09Towgs84(points[0])
        return position["lat"], position["lng"]

    def load_selected_route_preview(self) -> None:
        if not hasattr(self, "map_panel"):
            return
        location = self.selected_route_preview_location()
        if location is None:
            return
        lat, lng = location
        self.map_panel.set_center(lat, lng, force=True)

    def refresh_live_location(self) -> None:
        if not LOCATION_PATH.exists():
            if self.current_location is None:
                self.load_selected_route_preview()
            return

        try:
            stat = LOCATION_PATH.stat()
            if stat.st_mtime == self.last_location_mtime:
                return
            location = json.loads(LOCATION_PATH.read_text(encoding="utf-8"))
            lat = float(location["lat"])
            lng = float(location["lng"])
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
            return

        self.last_location_mtime = stat.st_mtime
        self.current_location = location
        self.map_panel.set_position(lat, lng)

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
    palette.setColor(palette.ColorGroup.All, palette.ColorRole.Window, QColor("#f8fafc"))
    palette.setColor(palette.ColorGroup.All, palette.ColorRole.WindowText, QColor("#0f172a"))
    palette.setColor(palette.ColorGroup.All, palette.ColorRole.Base, QColor("#ffffff"))
    palette.setColor(palette.ColorGroup.All, palette.ColorRole.AlternateBase, QColor("#f1f5f9"))
    palette.setColor(palette.ColorGroup.All, palette.ColorRole.ToolTipBase, QColor("#f8fafc"))
    palette.setColor(palette.ColorGroup.All, palette.ColorRole.ToolTipText, QColor("#0f172a"))
    palette.setColor(palette.ColorGroup.All, palette.ColorRole.Text, QColor("#0f172a"))
    palette.setColor(palette.ColorGroup.All, palette.ColorRole.Button, QColor("#ffffff"))
    palette.setColor(palette.ColorGroup.All, palette.ColorRole.ButtonText, QColor("#0f172a"))
    palette.setColor(palette.ColorGroup.All, palette.ColorRole.Highlight, QColor("#6366f1"))
    palette.setColor(palette.ColorGroup.All, palette.ColorRole.HighlightedText, QColor("#ffffff"))
    app.setPalette(palette)

    window = DesktopLauncher()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
