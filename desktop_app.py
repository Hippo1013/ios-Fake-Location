import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from html import escape
from pathlib import Path
from string import Template

import yaml
from PySide6.QtCore import QPointF, QRectF, QSize, QTimer, Qt, QUrl
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap, QTextCursor
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from util.desktop import app_data, python_options, runner_lock
from util.map_server import MapAssetServer
from util.map_coordinates import wgs84_to_gcj02, gcj02_to_bd09
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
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


def prepare_runtime_project(bundled_dir: Path) -> Path:
    runtime_dir = app_data() / "project"
    runtime_dir.mkdir(parents=True, exist_ok=True)

    for dirname in ("driver", "init", "util", "assets"):
        source = bundled_dir / dirname
        if source.exists():
            shutil.copytree(source, runtime_dir / dirname, dirs_exist_ok=True)

    for file_name in ("desktop_runner.py", "main.py", "run.py", "config.py", "requirements.txt"):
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

    return runtime_dir


def find_project_dir() -> Path:
    if getattr(sys, "frozen", False):
        return prepare_runtime_project(Path(sys._MEIPASS))
    return Path(__file__).resolve().parent


def find_runner_python() -> Path | None:
    if not getattr(sys, "frozen", False):
        return Path(sys.executable).resolve()

    candidates = []
    active = os.environ.get("CONDA_PREFIX")
    if active and Path(active).name.casefold() == ENV_NAME.casefold():
        candidates.append(Path(active) / "python.exe")
    registered = Path.home() / ".conda" / "environments.txt"
    if registered.is_file():
        for line in registered.read_text(encoding="utf-8", errors="replace").splitlines():
            if Path(line).name.casefold() == ENV_NAME.casefold():
                candidates.append(Path(line) / "python.exe")
    candidates.append(Path.home() / ".conda" / "envs" / ENV_NAME / "python.exe")
    for root in (Path.home(), Path(os.environ.get("ProgramData", "C:/ProgramData")), Path("D:/")):
        for name in ("miniconda3", "anaconda3", "miniforge3", "Anaconda", "Miniconda"):
            candidates.append(root / name / "envs" / ENV_NAME / "python.exe")
    return next((p for p in candidates if p.is_file()), None)


PROJECT_DIR = find_project_dir()
CONFIG_PATH = PROJECT_DIR / "config.yaml"
STATE_DIR = PROJECT_DIR / ".desktop_state"
LOG_PATH = STATE_DIR / "run.log"
STOP_PATH = STATE_DIR / "stop.request"
LOCATION_PATH = STATE_DIR / "current_location.json"
STATUS_PATH = STATE_DIR / "status.json"
RUNNER_PATH = PROJECT_DIR / "desktop_runner.py"
APP_ICON_PATH = PROJECT_DIR / "assets" / "app_icon.png"
THEME = {
    "bg": "#FAF9F5",
    "sidebar": "#F3F1EA",
    "surface": "#FFFFFF",
    "sunken": "#F7F5EF",
    "border": "#E8E5DB",
    "border_strong": "#D9D5C9",
    "text": "#1F1E1B",
    "text_2": "#5E5C55",
    "text_3": "#99968C",
    "accent": "#D97757",
    "accent_hover": "#C6613F",
    "accent_pressed": "#AE5334",
    "accent_soft": "#F6E6DD",
    "accent_disabled": "#EBC6B6",
    "ok": "#4F8A5B",
    "warn": "#C98A2B",
    "error": "#C0473A",
    "idle": "#A8A59B",
}

STYLESHEET_TEMPLATE = Template("""
    QMainWindow, QWidget#root, QWidget#main { background: $bg; }
    QFrame#sidebar { background: $sidebar; border: none; border-right: 1px solid $border; }
    QLabel#brandName { color: $text; }
    QLabel#sectionLabel { color: $text_3; font-size: 11px; font-weight: 600; }
    QListWidget#routeList { background: transparent; border: none; outline: 0; color: $text_2; font-size: 13px; }
    QListWidget#routeList::item { padding: 7px 10px; margin: 1px 0px; border: none; border-radius: 8px; }
    QListWidget#routeList::item:hover { background: rgba(31, 30, 27, 0.05); color: $text; }
    QListWidget#routeList::item:selected { background: rgba(31, 30, 27, 0.085); color: $text; }
    QFrame#divider { background: $border; border: none; }
    QLabel#deviceMark { background: $accent_soft; border-radius: 15px; }
    QLabel#footerTitle { color: $text; font-size: 12px; font-weight: 600; }
    QLabel#footerHint { color: $text_3; font-size: 11px; }

    QLabel#statusChip { background: $surface; color: $text_2; border: 1px solid $border; border-radius: 12px; padding: 0px 12px; font-size: 12px; }
    QLabel#spark { color: $accent; }
    QLabel#greeting { color: $text; }
    QLabel#subtitle { color: $text_2; font-size: 14px; }

    QFrame#composer { background: $surface; border: 1px solid $border; border-radius: 20px; }
    QLabel#eyebrow { color: $text_3; font-size: 11px; font-weight: 600; }
    QLabel#routeTitle { color: $text; }
    QLabel#chip { background: $sunken; color: $text; border: 1px solid $border; border-radius: 8px; padding: 4px 10px; font-size: 12px; }
    QLabel#stateDot { font-size: 12px; }
    QLabel#stateLabel { color: $text_2; font-size: 13px; }

    QFrame#panel { background: $surface; border: 1px solid $border; border-radius: 16px; }
    QLabel#panelTitle { color: $text; }
    QLabel#panelCaption { color: $text_3; font-size: 12px; }
    QLabel#locationStatus { color: $text_2; font-size: 12px; }
    QWidget#mapPanel { background: $surface; }
    QPlainTextEdit#logView {
        background: $sunken; color: #45433D; border: 1px solid $border; border-radius: 12px;
        padding: 8px 10px; selection-background-color: $accent_soft; selection-color: $text;
    }
    QSplitter::handle { background: transparent; }

    QPushButton {
        color: $text; background: $surface; border: 1px solid $border_strong; border-radius: 9px;
        padding: 7px 16px; font-size: 13px; font-weight: 500;
    }
    QPushButton:hover { background: $sunken; }
    QPushButton:pressed { background: #EFEDE5; }
    QPushButton:disabled { color: $text_3; background: $surface; border-color: $border; }
    QPushButton#primaryButton {
        color: #FFFFFF; background: $accent; border: none; border-radius: 10px;
        padding: 9px 18px; min-height: 20px; font-size: 14px; font-weight: 600;
    }
    QPushButton#primaryButton:hover { background: $accent_hover; }
    QPushButton#primaryButton:pressed { background: $accent_pressed; }
    QPushButton#primaryButton:disabled { color: #FFFFFF; background: $accent_disabled; }
    QPushButton#secondaryButton {
        color: $error; background: $surface; border: 1px solid $border_strong; border-radius: 10px;
        padding: 9px 18px; min-height: 20px; font-size: 14px; font-weight: 600;
    }
    QPushButton#secondaryButton:hover { background: #FBF1EE; border-color: #E3B9B0; }
    QPushButton#secondaryButton:pressed { background: #F6E2DC; }
    QPushButton#secondaryButton:disabled { color: $text_3; background: $surface; border-color: $border; }
    QPushButton#ghostButton {
        color: $text_2; background: transparent; border: none; border-radius: 8px; padding: 5px 10px; font-size: 12px;
    }
    QPushButton#ghostButton:hover { color: $text; background: rgba(31, 30, 27, 0.06); }
    QPushButton#ghostButton:pressed { background: rgba(31, 30, 27, 0.1); }

    QDialog, QMessageBox { background: $bg; }
    QDialog QLabel, QMessageBox QLabel { color: $text; }
    QLineEdit, QComboBox {
        color: $text; background: $surface; border: 1px solid $border_strong; border-radius: 8px;
        padding: 6px 10px; min-height: 18px; selection-background-color: $accent_soft; selection-color: $text;
    }
    QLineEdit:focus, QComboBox:focus { border: 1px solid $accent; }
    QComboBox::drop-down { border: none; width: 22px; }
    QComboBox QAbstractItemView {
        color: $text; background: $surface; border: 1px solid $border; outline: 0;
        selection-background-color: $accent_soft; selection-color: $text;
    }
    QToolTip { color: $bg; background: #2B2A26; border: none; border-radius: 6px; padding: 5px 8px; }

    QScrollBar:vertical { background: transparent; width: 10px; margin: 3px 2px; }
    QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px 3px; }
    QScrollBar::handle:vertical { background: rgba(31, 30, 27, 0.16); border-radius: 3px; min-height: 32px; }
    QScrollBar::handle:horizontal { background: rgba(31, 30, 27, 0.16); border-radius: 3px; min-width: 32px; }
    QScrollBar::handle:hover { background: rgba(31, 30, 27, 0.3); }
    QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; }
    QScrollBar::add-page, QScrollBar::sub-page { background: none; }
""")

SERIF_FAMILIES = ["Georgia", "SimSun", "Songti SC", "STSong", "serif"]


def build_stylesheet() -> str:
    return STYLESHEET_TEMPLATE.substitute(THEME)


def serif_font(size: float, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont()
    font.setFamilies(SERIF_FAMILIES)
    font.setPointSizeF(size)
    font.setWeight(weight)
    return font


def chip_html(label: str, value: str) -> str:
    return f"<span style='color:{THEME['text_3']}'>{escape(label)}</span>&nbsp;&nbsp;{escape(value)}"


def device_glyph(size: int, device_pixel_ratio: float) -> QPixmap:
    pixmap = QPixmap(round(size * device_pixel_ratio), round(size * device_pixel_ratio))
    pixmap.setDevicePixelRatio(device_pixel_ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(THEME["accent"]), 1.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    width, height = size * 0.5, size * 0.78
    body = QRectF((size - width) / 2, (size - height) / 2, width, height)
    painter.drawRoundedRect(body, 2.4, 2.4)
    painter.drawLine(QPointF(size / 2 - 1.5, body.bottom() - 2.4), QPointF(size / 2 + 1.5, body.bottom() - 2.4))
    painter.end()
    return pixmap


def time_greeting() -> str:
    hour = time.localtime().tm_hour
    if 5 <= hour < 11:
        return "早上好"
    if 11 <= hour < 13:
        return "中午好"
    if 13 <= hour < 18:
        return "下午好"
    return "晚上好"


@dataclass(frozen=True)
class RouteOption:
    file_name: str
    display_name: str


def runner_is_active() -> bool:
    with runner_lock(STATE_DIR) as acquired:
        return not acquired


def check_runner_python(python: Path) -> None:
    with python_options(python) as options:
        check = subprocess.run(
            [str(python), "-B", "-c", "from util.environment import check_environment; check_environment()"],
            cwd=str(PROJECT_DIR), capture_output=True, encoding="utf-8", errors="replace", timeout=15,
            **options,
        )
    if check.returncode:
        raise RuntimeError(check.stderr.strip() or "Python 环境检查失败。")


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


class LiveMapPanel(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("mapPanel")
        self.pending = None
        self.ready = False
        self.settings_path = app_data() / "map_settings.json"
        try:
            self.config = json.loads(self.settings_path.read_text(encoding="utf-8"))
            if not isinstance(self.config, dict):
                raise ValueError("Invalid map settings")
        except (OSError, ValueError):
            self.config = {"provider": "osm"}
        self.web_view = QWebEngineView(self)
        self.web_view.setObjectName("mapView")
        self.web_view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.asset_server = MapAssetServer(PROJECT_DIR / "assets/map")
        QApplication.instance().aboutToQuit.connect(self.asset_server.close)
        self.map_profile = QWebEngineProfile("FakeLocationMaps", self)
        self.web_view.setPage(QWebEnginePage(self.map_profile, self.web_view))
        self.web_view.page().setBackgroundColor(QColor(THEME["surface"]))
        profile = self.map_profile
        profile.setHttpUserAgent(profile.httpUserAgent() + " FakeLocation/2.0 (+https://github.com/Hippo1013/ios-Fake-Location)")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.web_view)
        self.web_view.loadFinished.connect(self.loaded)
        self.reload_map()

    def reload_map(self):
        self.ready = False
        self.web_view.setUrl(QUrl(self.asset_server.url))

    def loaded(self, ok):
        self.ready = ok
        if ok:
            self.web_view.page().runJavaScript("window.initializeMap(" + json.dumps(self.config) + ");")
            if self.pending:
                self.send(self.pending)

    def send(self, payload):
        self.pending = payload
        if self.ready:
            self.web_view.page().runJavaScript("window.updatePosition(" + json.dumps(payload) + ");")

    def set_center(self, lat, lng, *, force=False):
        self.set_position(lat, lng, preview=True)

    def set_position(self, lat, lng, preview=False):
        gcj_lat, gcj_lng = wgs84_to_gcj02(lat, lng)
        bd_lat, bd_lng = gcj02_to_bd09(gcj_lat, gcj_lng)
        self.send(dict(lat=lat, lng=lng, gcjLat=gcj_lat, gcjLng=gcj_lng,
                       bdLat=bd_lat, bdLng=bd_lng, preview=preview))

    def configure(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("地图设置")
        dialog.setMinimumWidth(440)
        form = QFormLayout(dialog)
        form.setContentsMargins(22, 20, 22, 18)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(12)
        provider = QComboBox()
        for label, value in (("OpenStreetMap（无需 Key）", "osm"), ("高德地图", "amap"), ("百度地图", "baidu")):
            provider.addItem(label, value)
        provider.setCurrentIndex(max(0, provider.findData(self.config.get("provider", "osm"))))
        key = QLineEdit(self.config.get("key", ""))
        security = QLineEdit(self.config.get("security", ""))
        key.setEchoMode(QLineEdit.EchoMode.Password)
        security.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("地图", provider)
        form.addRow("浏览器端 Key / AK", key)
        form.addRow("高德安全密钥", security)
        note = QLabel("仅保存在本机；不会提交到仓库。选择浏览器端地图 API，域名 / Referer 白名单允许 127.0.0.1。")
        note.setWordWrap(True)
        note.setStyleSheet(f"color: {THEME['text_3']}; font-size: 12px;")
        form.addRow(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        config = dict(provider=provider.currentData(), key=key.text().strip(), security=security.text().strip())
        if config["provider"] != "osm" and not config["key"]:
            QMessageBox.warning(self, "缺少 Key", "请填写浏览器端 Key / AK。")
            return
        if config["provider"] == "amap" and not config["security"]:
            QMessageBox.warning(self, "缺少安全密钥", "请填写高德 securityJsCode。")
            return
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.settings_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            json.dump(config, output)
        self.config = config
        self.reload_map()


class DesktopLauncher(QMainWindow):
    def __init__(self):
        super().__init__()
        self.routes = scan_routes()
        self.config = read_config()
        self.log_offset = 0
        self.running = False
        self.runner_process = None
        self.last_start_time = 0.0
        self.current_location: dict | None = None
        self.last_location_mtime = 0.0

        self.setWindowTitle("Fake Location")
        if APP_ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(APP_ICON_PATH)))
        available = self.screen().availableGeometry()
        self.resize(min(1200, available.width()), min(800, available.height() - 40))
        self.setMinimumSize(min(1000, available.width()), min(680, available.height() - 40))
        self.titlebar_inset = 0
        if hasattr(Qt.WindowType, "ExpandedClientAreaHint"):
            # Let the warm background run under the transparent title bar.
            self.setWindowFlag(Qt.WindowType.ExpandedClientAreaHint, True)
            self.setWindowFlag(Qt.WindowType.NoTitleBarBackgroundHint, True)
            self.titlebar_inset = 24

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
        self.location_timer.setInterval(200)
        self.location_timer.timeout.connect(self.refresh_live_location)
        self.location_timer.start()

    def build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        # The title bar inset is handled per column so the sidebar can run under the title bar.
        self.setAttribute(Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea, False)
        root.setAttribute(Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea, False)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.build_sidebar())
        outer.addWidget(self.build_main(), stretch=1)
        self.setCentralWidget(root)
        self.route_list.currentRowChanged.connect(self.update_route_preview)

    def build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(248)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 16 + self.titlebar_inset, 12, 14)
        layout.setSpacing(0)

        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 4, 0)
        brand.setSpacing(9)
        logo = QLabel()
        logo.setObjectName("brandLogo")
        if APP_ICON_PATH.exists():
            logo.setPixmap(QIcon(str(APP_ICON_PATH)).pixmap(QSize(30, 30), self.devicePixelRatioF()))
        logo.setFixedSize(30, 30)
        name = QLabel("Fake Location")
        name.setObjectName("brandName")
        name.setFont(serif_font(19, QFont.Weight.Medium))
        brand.addWidget(logo)
        brand.addWidget(name)
        brand.addStretch()
        layout.addLayout(brand)
        layout.addSpacing(22)

        section = QLabel("路线")
        section.setObjectName("sectionLabel")
        section.setContentsMargins(10, 0, 0, 6)
        layout.addWidget(section)

        self.route_list = QListWidget()
        self.route_list.setObjectName("routeList")
        self.route_list.setFrameShape(QFrame.Shape.NoFrame)
        self.route_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.route_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.route_list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        for route in self.routes:
            item = QListWidgetItem(route.display_name)
            item.setData(Qt.ItemDataRole.UserRole, route.file_name)
            item.setToolTip(route.file_name)
            self.route_list.addItem(item)
        if self.routes:
            self.route_list.setCurrentRow(0)
        layout.addWidget(self.route_list, stretch=1)

        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFixedHeight(1)
        layout.addSpacing(10)
        layout.addWidget(divider)
        layout.addSpacing(12)

        footer = QHBoxLayout()
        footer.setContentsMargins(8, 0, 4, 0)
        footer.setSpacing(10)
        device_mark = QLabel()
        device_mark.setObjectName("deviceMark")
        device_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        device_mark.setPixmap(device_glyph(16, self.devicePixelRatioF()))
        device_mark.setFixedSize(30, 30)
        footer_text = QVBoxLayout()
        footer_text.setSpacing(1)
        self.admin_badge = QLabel()
        self.admin_badge.setObjectName("footerTitle")
        footer_hint = QLabel("iOS 17+ 自动使用 RSD 通道")
        footer_hint.setObjectName("footerHint")
        footer_text.addWidget(self.admin_badge)
        footer_text.addWidget(footer_hint)
        footer.addWidget(device_mark)
        footer.addLayout(footer_text, stretch=1)
        layout.addLayout(footer)
        return sidebar

    def build_main(self) -> QWidget:
        main = QWidget()
        main.setObjectName("main")
        layout = QVBoxLayout(main)
        layout.setContentsMargins(32, 12, 32, 24)
        layout.setSpacing(0)

        top_bar = QHBoxLayout()
        # Windows places the native minimize/maximize/close buttons on the right.
        caption_space = 144 if self.titlebar_inset and sys.platform == "win32" else 0
        top_bar.setContentsMargins(0, 0, caption_space, 0)
        top_bar.addStretch()
        self.status_chip = QLabel()
        self.status_chip.setObjectName("statusChip")
        self.status_chip.setFixedHeight(26)
        top_bar.addWidget(self.status_chip)
        layout.addLayout(top_bar)
        layout.addSpacing(18)

        hero = QHBoxLayout()
        hero.setSpacing(12)
        hero.addStretch()
        spark = QLabel("✻")
        spark.setObjectName("spark")
        spark.setFont(serif_font(30))
        greeting = QLabel(f"{time_greeting()}，今天想去哪里？")
        greeting.setObjectName("greeting")
        greeting.setFont(serif_font(30))
        hero.addWidget(spark)
        hero.addWidget(greeting)
        hero.addStretch()
        layout.addLayout(hero)
        layout.addSpacing(6)
        subtitle = QLabel("在左侧选择路线，连接并解锁 iPhone，然后开始模拟定位。")
        subtitle.setObjectName("subtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle)
        layout.addSpacing(22)

        layout.addWidget(self.build_composer())
        layout.addSpacing(18)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setObjectName("panelSplitter")
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(16)
        splitter.addWidget(self.build_location_panel())
        splitter.addWidget(self.build_log_panel())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([560, 420])
        layout.addWidget(splitter, stretch=1)
        return main

    def build_composer(self) -> QFrame:
        composer = QFrame()
        composer.setObjectName("composer")
        shadow = QGraphicsDropShadowEffect(composer)
        shadow.setBlurRadius(32)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(84, 60, 30, 24))
        composer.setGraphicsEffect(shadow)

        layout = QVBoxLayout(composer)
        layout.setContentsMargins(22, 18, 18, 16)
        layout.setSpacing(0)

        eyebrow = QLabel("当前路线")
        eyebrow.setObjectName("eyebrow")
        layout.addWidget(eyebrow)
        layout.addSpacing(4)

        self.route_title = QLabel("未选择")
        self.route_title.setObjectName("routeTitle")
        self.route_title.setFont(serif_font(22, QFont.Weight.Medium))
        layout.addWidget(self.route_title)
        layout.addSpacing(10)

        chips = QHBoxLayout()
        chips.setSpacing(8)
        self.route_preview = QLabel()
        self.route_preview.setObjectName("chip")
        self.summary_loc_val = self.route_preview
        self.summary_speed_val = QLabel()
        self.summary_speed_val.setObjectName("chip")
        self.summary_path_val = QLabel()
        self.summary_path_val.setObjectName("chip")
        self.summary_path_val.setToolTip(str(CONFIG_PATH))
        coordinate_chip = QLabel(chip_html("坐标", "BD-09 → WGS-84"))
        coordinate_chip.setObjectName("chip")
        for chip in (self.route_preview, self.summary_speed_val, self.summary_path_val, coordinate_chip):
            chip.setTextFormat(Qt.TextFormat.RichText)
            chips.addWidget(chip)
        chips.addStretch()
        layout.addLayout(chips)
        layout.addSpacing(16)

        action_row = QHBoxLayout()
        action_row.setSpacing(10)
        self.state_dot = QLabel("●")
        self.state_dot.setObjectName("stateDot")
        self.state_dot.setFixedWidth(14)
        self.state_label = QLabel()
        self.state_label.setObjectName("stateLabel")
        self.state_label.setWordWrap(True)
        self.state_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.stop_button = QPushButton("停止")
        self.stop_button.setObjectName("secondaryButton")
        self.stop_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_button.clicked.connect(self.stop_location)
        self.start_button = QPushButton("启动虚拟定位  ↑")
        self.start_button.setObjectName("primaryButton")
        self.start_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_button.clicked.connect(self.start_location)
        action_row.addWidget(self.state_dot, alignment=Qt.AlignmentFlag.AlignVCenter)
        action_row.addWidget(self.state_label, stretch=1)
        action_row.addSpacing(8)
        action_row.addWidget(self.stop_button)
        action_row.addWidget(self.start_button)
        layout.addLayout(action_row)
        return composer

    def panel_header(self, title_text: str, caption_text: str) -> tuple[QHBoxLayout, QVBoxLayout]:
        header = QHBoxLayout()
        header.setSpacing(8)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        title = QLabel(title_text)
        title.setObjectName("panelTitle")
        title.setFont(serif_font(17, QFont.Weight.Medium))
        caption = QLabel(caption_text)
        caption.setObjectName("panelCaption")
        titles.addWidget(title)
        titles.addWidget(caption)
        header.addLayout(titles, stretch=1)
        return header, titles

    def build_location_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 16, 16)
        layout.setSpacing(12)

        header, _ = self.panel_header("实时位置", "发送到 iOS 的 WGS-84 坐标")
        map_settings = QPushButton("地图设置")
        map_settings.setObjectName("ghostButton")
        map_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        header.addWidget(map_settings, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self.location_status = QLabel("路线预览 · 非设备实时位置")
        self.location_status.setObjectName("locationStatus")
        self.location_status.setWordWrap(True)
        layout.addWidget(self.location_status)

        self.map_panel = LiveMapPanel()
        map_settings.clicked.connect(self.map_panel.configure)
        self.map_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.map_panel, stretch=1)
        return panel

    def build_log_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 16, 16)
        layout.setSpacing(12)

        header, _ = self.panel_header("运行日志", "连接、镜像准备与定位过程")
        self.clear_log_button = QPushButton("清空")
        self.clear_log_button.setObjectName("ghostButton")
        self.clear_log_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_log_button.clicked.connect(self.clear_log)
        header.addWidget(self.clear_log_button, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setFrameShape(QFrame.Shape.NoFrame)
        self.log_view.setPlaceholderText("启动后，运行日志会显示在这里。")
        self.log_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.log_view, stretch=1)
        return panel

    def apply_styles(self) -> None:
        mono = QFont("Menlo" if sys.platform == "darwin" else "Consolas")
        mono.setPointSizeF(11.5)
        self.log_view.setFont(mono)

    def refresh_from_config(self) -> None:
        current_route = self.config.get("routeConfig", "")
        for row in range(self.route_list.count()):
            if self.route_list.item(row).data(Qt.ItemDataRole.UserRole) == current_route:
                self.route_list.setCurrentRow(row)
                break
        self.update_route_preview()
        self.refresh_run_state()
        self.load_selected_route_preview()

    def update_route_preview(self) -> None:
        route_file = self.selected_route()
        route_path = PROJECT_DIR / route_file if route_file else None
        speed = f"{self.config.get('v', '?')} m/s"
        track = route_utils.is_track_route(route_file)
        if track:
            speed = route_utils.track_pace_label()
        self.summary_speed_val.setToolTip(
            f"每次启动时各公里独立浮动 ±{route_utils.TRACK_PACE_LIMIT} 秒，实际目标见运行日志" if track else ""
        )
        self.route_title.setText(route_display_name(route_file) if route_file else "未选择路线")
        self.route_preview.setText(chip_html("文件", route_file or "未选择"))
        self.summary_speed_val.setText(chip_html("基准配速" if track else "速度", speed))
        self.summary_path_val.setText(chip_html("配置", CONFIG_PATH.name))

        self.start_button.setEnabled(bool(route_path and route_path.exists()) and not self.running)
        if hasattr(self, "map_panel") and not self.current_location:
            self.load_selected_route_preview()

    def selected_route(self) -> str:
        item = self.route_list.currentItem()
        return (item.data(Qt.ItemDataRole.UserRole) or "") if item else ""

    def save_selected_route(self) -> None:
        route_file = self.selected_route()
        if not route_file:
            raise RuntimeError("未选择路线")
        self.config = read_config()
        self.config["routeConfig"] = route_file
        write_config(self.config)
        self.update_route_preview()

    def start_location(self) -> None:
        if self.running or runner_is_active():
            return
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
                f"没有找到可用的 Python。请确认 {ENV_NAME} 环境存在，或从已激活该环境的 Anaconda Prompt 启动本程序。",
            )
            return

        try:
            check_runner_python(runner_python)
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            QMessageBox.critical(self, "环境检查失败", str(exc))
            return

        self.save_selected_route()
        STATUS_PATH.unlink(missing_ok=True)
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
            with python_options(runner_python) as options:
                self.runner_process = subprocess.Popen(
                    args, cwd=str(PROJECT_DIR), stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, **options,
                )
        except Exception as exc:
            QMessageBox.critical(self, "启动失败", f"无法启动定位进程:\n{exc}")
            self.running = False
            self.refresh_run_state()
            return

        self.running = True
        self.last_start_time = time.time()
        self.refresh_run_state()
        self.append_log("正在启动定位进程，无需管理员权限。\n")

    def stop_location(self) -> None:
        STOP_PATH.parent.mkdir(exist_ok=True)
        STOP_PATH.write_text("stop", encoding="utf-8")
        self.append_log("\n已请求停止。请等待定位清理完成。\n")
        self.refresh_run_state()

    def refresh_run_state(self) -> None:
        try:
            state = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = {}
        if not isinstance(state, dict):
            state = {}
        phase = state.get("phase", "idle")
        child_alive = self.runner_process is not None and self.runner_process.poll() is None
        self.running = child_alive or runner_is_active()
        if self.running:
            message = state.get("message", "正在启动定位进程……")
            color, chip = (THEME["ok"], "运行中") if phase == "running" else (THEME["warn"], "启动中")
        elif phase == "error":
            message = state.get("message", "定位失败，请查看日志。")
            color, chip = THEME["error"], "出错"
        elif phase == "stopped":
            message = state.get("message", "已停止。")
            color, chip = THEME["idle"], "已停止"
            if self.current_location is not None:
                self.current_location = None
                self.load_selected_route_preview()
        elif phase != "idle" or self.last_start_time:
            message = "定位进程已退出，未确认清理完成。请查看日志。"
            color, chip = THEME["error"], "异常退出"
        else:
            message = "待启动。请连接并解锁设备；iOS 16 及以上需开启开发者模式。"
            color, chip = THEME["idle"], "待启动"
        self.state_label.setText(str(message))
        self.state_dot.setStyleSheet(f"color: {color};")
        self.status_chip.setText(f"<span style='color:{color}'>●</span>&nbsp;&nbsp;{chip}")
        self.admin_badge.setText("USB 定位 · 无需管理员权限")
        self.start_button.setEnabled(bool(self.selected_route()) and not self.running)
        self.stop_button.setEnabled(self.running)

    def in_titlebar(self, event) -> bool:
        return (
            self.titlebar_inset > 0
            and event.button() == Qt.MouseButton.LeftButton
            and event.position().y() <= self.titlebar_inset + 14
        )

    def mousePressEvent(self, event) -> None:
        # Background clicks propagate here; keep the expanded title bar draggable.
        if self.in_titlebar(event) and self.windowHandle() is not None:
            self.windowHandle().startSystemMove()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if self.in_titlebar(event):
            self.showNormal() if self.isMaximized() else self.showMaximized()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def closeEvent(self, event) -> None:
        if self.running or runner_is_active():
            self.stop_location()
            self.append_log("请等待定位停止后再关闭窗口。\n")
            event.ignore()
        else:
            event.accept()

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
        preview = (self.selected_route(), lat, lng)
        if getattr(self, "_last_preview", None) != preview or self.current_location is not None:
            self.map_panel.set_center(lat, lng, force=True)
            self._last_preview = preview
        self.location_status.setText("路线预览 · 非设备实时位置")

    def refresh_live_location(self) -> None:
        if not LOCATION_PATH.exists():
            if self.current_location is None:
                self.load_selected_route_preview()
            else:
                self.location_status.setText("位置更新已停止 · 最后发送位置，非手机回读")
            return

        try:
            stat = LOCATION_PATH.stat()
            location = json.loads(LOCATION_PATH.read_text(encoding="utf-8"))
            lat = float(location["lat"])
            lng = float(location["lng"])
            age = max(0.0, time.time() - float(location["timestamp"]))
            if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
                return
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
            return

        freshness = "更新延迟" if age > 2 else "已发送到 iOS"
        self.location_status.setText(
            f"{freshness} · {age:.1f} 秒前 · 非手机回读\n{lat:.6f}, {lng:.6f} (WGS-84)"
        )
        if stat.st_mtime == self.last_location_mtime:
            return
        self._last_preview = None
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
    roles = palette.ColorRole
    for role, color in (
        (roles.Window, THEME["bg"]),
        (roles.WindowText, THEME["text"]),
        (roles.Base, THEME["surface"]),
        (roles.AlternateBase, THEME["sunken"]),
        (roles.ToolTipBase, "#2B2A26"),
        (roles.ToolTipText, THEME["bg"]),
        (roles.PlaceholderText, THEME["text_3"]),
        (roles.Text, THEME["text"]),
        (roles.Button, THEME["surface"]),
        (roles.ButtonText, THEME["text"]),
        (roles.Highlight, THEME["accent"]),
        (roles.HighlightedText, "#FFFFFF"),
        (roles.Link, THEME["accent"]),
    ):
        palette.setColor(palette.ColorGroup.All, role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(build_stylesheet())

    window = DesktopLauncher()
    window.show()
    if "--smoke-test" in sys.argv:
        # Exercise WebEngine and the external worker environment without USB traffic.
        python = find_runner_python()
        if not python or not window.routes:
            return 2
        for row in range(window.route_list.count()):
            window.route_list.setCurrentRow(row)
            if window.selected_route_preview_location() is None:
                return 6
            track = route_utils.is_track_route(window.selected_route())
            if track != ("基准配速" in window.summary_speed_val.text()):
                return 7
        window.refresh_from_config()
        check_runner_python(python)
        with python_options(python) as options:
            subprocess.run(
                [str(python), "-c", "import desktop_runner, main, driver.backend, "
                 "pymobiledevice3.remote.userspace_tunnel"],
                cwd=PROJECT_DIR, check=True, timeout=30, **options,
            )

        def verify_page(ok):
            if not ok:
                app.exit(3)
                return
            window.map_panel.web_view.page().runJavaScript(
                "typeof L === 'object' && typeof window.updatePosition === 'function'",
                lambda ready: app.exit(0 if ready else 4),
            )
        if window.map_panel.ready:
            QTimer.singleShot(0, lambda: verify_page(True))
        else:
            window.map_panel.web_view.loadFinished.connect(verify_page)
        QTimer.singleShot(30000, lambda: app.exit(5))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
