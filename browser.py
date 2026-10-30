import ctypes
import json
import math
import os
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

# Must be configured before importing PyQt6 WebEngine to prevent Chromium sandbox
# breakpoint (0x80000003) on Windows 11 + Python 3.13
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox")

from PyQt6.QtCore import (
    QEvent,
    QObject,
    QPointF,
    QRectF,
    QSize,
    QStandardPaths,
    Qt,
    QThread,
    QTimer,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QAction,
    QColor,
    QIcon,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QShortcut,
)
from PyQt6.QtWebEngineCore import (
    QWebEngineDownloadRequest,
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QStatusBar,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

# Application Metadata & Update Endpoint
APP_VERSION = "1.0.0"
GITHUB_REPO = "mattcoc/stealth-browser"
GITHUB_RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
GITHUB_RELEASES_PAGE = f"https://github.com/{GITHUB_REPO}/releases/latest"

# Win32 Constants
WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011
GA_ROOT = 2

# Store all browser data (cookies, cache, bookmarks, history, settings) in %LOCALAPPDATA%
# so zero files or folders are ever created in the directory where the .exe is launched.
LOCAL_APPDATA = Path(
    os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))
)
DATA_DIR = LOCAL_APPDATA / "Autodesk" / "AutoCAD_2026_Cache"
BOOKMARKS_FILE = DATA_DIR / "bookmarks.json"
HISTORY_FILE = DATA_DIR / "history.json"
SETTINGS_FILE = DATA_DIR / "settings.json"

SEARCH_ENGINES = {
    "Google": "https://www.google.com/search?q=",
    "DuckDuckGo": "https://duckduckgo.com/?q=",
    "Brave Search": "https://search.brave.com/search?q=",
    "Bing": "https://www.bing.com/search?q=",
    "Startpage": "https://www.startpage.com/do/dsearch?query=",
}

DISGUISE_PRESETS = {
    "autocad": {
        "label": "Autodesk AutoCAD 2026",
        "title": "Autodesk AutoCAD 2026 - [Drawing1.dwg]",
        "app_id": "Autodesk.AutoCAD.2026.Stealth",
    },
    "excel": {
        "label": "Microsoft Excel",
        "title": "Book1.xlsx - Excel",
        "app_id": "Microsoft.Office.Excel.Stealth",
    },
    "vscode": {
        "label": "Visual Studio Code",
        "title": "main.py - workspace - Visual Studio Code",
        "app_id": "Microsoft.VisualStudioCode.Stealth",
    },
    "notepad": {
        "label": "Windows Notepad",
        "title": "notes.txt - Notepad",
        "app_id": "Microsoft.WindowsNotepad.Stealth",
    },
    "dynamic": {
        "label": "Standard Browser Title",
        "title": None,
        "app_id": "Mozilla.Firefox.Stealth",
    },
}

DEFAULT_SETTINGS = {
    "home_url": "https://www.google.com",
    "search_engine": "Google",
    "default_zoom": 100,
    "stealth_on_startup": True,
    "disguise_mode": "autocad",
    "ghost_taskbar_on_startup": False,
    "window_opacity": 100,
    "show_bookmarks_bar": True,
    "check_updates_on_startup": True,
}


def parse_version(version_str: str) -> tuple:
    """Converts a version string like 'v1.2.3' into a comparable integer tuple (1, 2, 3)."""
    cleaned = version_str.strip().lstrip("vV").split("-")[0]
    parts = []
    for p in cleaned.split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    return tuple(parts or [0])


class UpdateCheckerThread(QThread):
    """
    Background worker that checks GitHub Releases API for a newer version of Stealth Browser
    without blocking the UI thread.
    """

    update_found = pyqtSignal(str, str, str)  # (latest_version, download_url, release_notes)
    up_to_date = pyqtSignal(str)              # (current_version)
    check_failed = pyqtSignal(str)            # (error_message)

    def run(self):
        try:
            req = urllib.request.Request(
                GITHUB_RELEASES_API,
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": f"StealthBrowser/{APP_VERSION}",
                },
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            tag_name = data.get("tag_name", "")
            if not tag_name:
                self.check_failed.emit("No release tags found on GitHub.")
                return

            remote_ver = parse_version(tag_name)
            local_ver = parse_version(APP_VERSION)

            # Find direct .exe or .zip asset URL if attached to the release
            download_url = data.get("html_url", GITHUB_RELEASES_PAGE)
            for asset in data.get("assets", []):
                name = asset.get("name", "").lower()
                if name.endswith((".exe", ".zip")):
                    download_url = asset.get("browser_download_url", download_url)
                    break

            notes = data.get("body", "") or "A new version of Stealth Browser is available."
            if remote_ver > local_ver:
                self.update_found.emit(tag_name.lstrip("vV"), download_url, notes)
            else:
                self.up_to_date.emit(APP_VERSION)
        except Exception as e:
            self.check_failed.emit(str(e))


def set_process_app_id(app_id: str = "Autodesk.AutoCAD.2026.Stealth") -> None:
    """
    Sets the explicit AppUserModelID on Windows so the taskbar displays our custom
    disguise icon instead of grouping under the default Python executable icon.
    """
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        except Exception:
            pass


def set_window_capture_protection(hwnd: int, enable: bool = True) -> bool:
    """
    Applies or removes WDA_EXCLUDEFROMCAPTURE on a top-level HWND belonging to this process.
    """
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        user32 = ctypes.windll.user32
        root_hwnd = user32.GetAncestor(int(hwnd), GA_ROOT) or int(hwnd)
        affinity = WDA_EXCLUDEFROMCAPTURE if enable else WDA_NONE
        res = user32.SetWindowDisplayAffinity(int(root_hwnd), affinity)
        return bool(res)
    except Exception:
        return False


def create_disguise_icon(preset: str = "autocad") -> QIcon:
    """
    Loads the original extracted .ico file for the requested disguise preset
    ('autocad', 'excel', 'vscode', 'notepad') from assets/icons/ or %LOCALAPPDATA%,
    falling back to programmatic rendering if unavailable.
    """
    script_dir = Path(__file__).resolve().parent
    candidate_paths = [
        script_dir / "assets" / "icons" / f"{preset}.ico",
        DATA_DIR / "icons" / f"{preset}.ico",
    ]
    for ico_path in candidate_paths:
        if ico_path.exists():
            loaded = QIcon(str(ico_path))
            if not loaded.isNull():
                return loaded

    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        s = float(size)
        margin = s * 0.06
        rect = QRectF(margin, margin, s - 2 * margin, s - 2 * margin)
        radius = s * 0.18

        if preset == "excel":
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0.0, QColor("#21A366"))
            grad.setColorAt(0.55, QColor("#107C41"))
            grad.setColorAt(1.0, QColor("#0B532B"))
            painter.setPen(QPen(QColor("#33C481"), max(1.0, s * 0.03)))
            painter.setBrush(grad)
            painter.drawRoundedRect(rect, radius, radius)

            painter.setPen(QPen(QColor(255, 255, 255, 45), max(1.0, s * 0.02)))
            painter.drawLine(QPointF(s * 0.25, s * 0.35), QPointF(s * 0.75, s * 0.35))
            painter.drawLine(QPointF(s * 0.25, s * 0.50), QPointF(s * 0.75, s * 0.50))
            painter.drawLine(QPointF(s * 0.25, s * 0.65), QPointF(s * 0.75, s * 0.65))

            pen_x = QPen(QColor("#FFFFFF"), max(2.0, s * 0.11), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen_x)
            painter.drawLine(QPointF(s * 0.30, s * 0.26), QPointF(s * 0.70, s * 0.74))
            painter.drawLine(QPointF(s * 0.70, s * 0.26), QPointF(s * 0.30, s * 0.74))

        elif preset == "vscode":
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0.0, QColor("#24ADF3"))
            grad.setColorAt(0.6, QColor("#007ACC"))
            grad.setColorAt(1.0, QColor("#005A9E"))
            painter.setPen(QPen(QColor("#4FC3F7"), max(1.0, s * 0.03)))
            painter.setBrush(grad)
            painter.drawRoundedRect(rect, radius, radius)

            pen_v = QPen(QColor("#FFFFFF"), max(2.0, s * 0.095), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen_v)
            path = QPainterPath()
            path.moveTo(s * 0.68, s * 0.24)
            path.lineTo(s * 0.30, s * 0.62)
            path.lineTo(s * 0.22, s * 0.50)
            path.lineTo(s * 0.30, s * 0.38)
            path.lineTo(s * 0.68, s * 0.76)
            path.lineTo(s * 0.68, s * 0.24)
            painter.drawPath(path)

        elif preset == "notepad":
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0.0, QColor("#4CC2FF"))
            grad.setColorAt(1.0, QColor("#0067C0"))
            painter.setPen(QPen(QColor("#75D1FF"), max(1.0, s * 0.03)))
            painter.setBrush(grad)
            painter.drawRoundedRect(rect, radius, radius)

            pen_l = QPen(QColor("#FFFFFF"), max(1.5, s * 0.065), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen_l)
            painter.drawLine(QPointF(s * 0.28, s * 0.34), QPointF(s * 0.72, s * 0.34))
            painter.drawLine(QPointF(s * 0.28, s * 0.50), QPointF(s * 0.72, s * 0.50))
            painter.drawLine(QPointF(s * 0.28, s * 0.66), QPointF(s * 0.56, s * 0.66))

        elif preset == "dynamic":
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0.0, QColor("#FF9500"))
            grad.setColorAt(0.5, QColor("#E63956"))
            grad.setColorAt(1.0, QColor("#7542E5"))
            painter.setPen(QPen(QColor("#FFB74D"), max(1.0, s * 0.03)))
            painter.setBrush(grad)
            painter.drawEllipse(rect)

        else:  # Default: 'autocad'
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0.0, QColor("#E51937"))
            grad.setColorAt(0.55, QColor("#B80F28"))
            grad.setColorAt(1.0, QColor("#7A0617"))

            painter.setPen(QPen(QColor("#FF4D67"), max(1.0, s * 0.03)))
            painter.setBrush(grad)
            painter.drawRoundedRect(rect, radius, radius)

            grid_pen = QPen(QColor(255, 255, 255, 32), max(1.0, s * 0.015))
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(s * 0.2, s * 0.5), QPointF(s * 0.8, s * 0.5))
            painter.drawLine(QPointF(s * 0.5, s * 0.2), QPointF(s * 0.5, s * 0.8))

            path = QPainterPath()
            path.moveTo(s * 0.50, s * 0.17)
            path.lineTo(s * 0.80, s * 0.81)
            path.lineTo(s * 0.66, s * 0.81)
            path.lineTo(s * 0.59, s * 0.65)
            path.lineTo(s * 0.41, s * 0.65)
            path.lineTo(s * 0.34, s * 0.81)
            path.lineTo(s * 0.20, s * 0.81)
            path.closeSubpath()

            cutout = QPainterPath()
            cutout.moveTo(s * 0.50, s * 0.35)
            cutout.lineTo(s * 0.44, s * 0.53)
            cutout.lineTo(s * 0.56, s * 0.53)
            cutout.closeSubpath()
            path = path.subtracted(cutout)

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawPath(path)

            bevel = QPolygonF(
                [
                    QPointF(s * 0.50, s * 0.17),
                    QPointF(s * 0.80, s * 0.81),
                    QPointF(s * 0.66, s * 0.81),
                    QPointF(s * 0.50, s * 0.44),
                ]
            )
            painter.setBrush(QColor(220, 225, 235, 95))
            painter.drawPolygon(bevel)

        painter.end()
        icon.addPixmap(pixmap)

    return icon


def create_autocad_icon() -> QIcon:
    return create_disguise_icon("autocad")


def create_firefox_icon(name: str, color: str = "#FBFBFE", size: int = 32) -> QIcon:
    """
    Renders crisp Firefox Proton-style thin-stroke vector icons for the toolbar and tabs.
    """
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    s = float(size)
    stroke = max(1.8, s * 0.082)
    pen = QPen(QColor(color), stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if name == "back":
        p.drawLine(QPointF(s * 0.78, s * 0.50), QPointF(s * 0.22, s * 0.50))
        chevron = QPainterPath()
        chevron.moveTo(s * 0.46, s * 0.24)
        chevron.lineTo(s * 0.20, s * 0.50)
        chevron.lineTo(s * 0.46, s * 0.76)
        p.drawPath(chevron)

    elif name == "forward":
        p.drawLine(QPointF(s * 0.22, s * 0.50), QPointF(s * 0.78, s * 0.50))
        chevron = QPainterPath()
        chevron.moveTo(s * 0.54, s * 0.24)
        chevron.lineTo(s * 0.80, s * 0.50)
        chevron.lineTo(s * 0.54, s * 0.76)
        p.drawPath(chevron)

    elif name == "reload":
        rect = QRectF(s * 0.20, s * 0.20, s * 0.60, s * 0.60)
        p.drawArc(rect, 35 * 16, 295 * 16)
        arrow = QPainterPath()
        arrow.moveTo(s * 0.62, s * 0.17)
        arrow.lineTo(s * 0.80, s * 0.34)
        arrow.lineTo(s * 0.61, s * 0.37)
        p.drawPath(arrow)

    elif name == "home":
        roof = QPainterPath()
        roof.moveTo(s * 0.16, s * 0.48)
        roof.lineTo(s * 0.50, s * 0.18)
        roof.lineTo(s * 0.84, s * 0.48)
        p.drawPath(roof)

        walls = QPainterPath()
        walls.moveTo(s * 0.26, s * 0.42)
        walls.lineTo(s * 0.26, s * 0.80)
        walls.lineTo(s * 0.74, s * 0.80)
        walls.lineTo(s * 0.74, s * 0.42)
        p.drawPath(walls)

        door = QPainterPath()
        door.moveTo(s * 0.43, s * 0.80)
        door.lineTo(s * 0.43, s * 0.58)
        door.lineTo(s * 0.57, s * 0.58)
        door.lineTo(s * 0.57, s * 0.80)
        p.drawPath(door)

    elif name == "bookmark":
        cx, cy = s * 0.50, s * 0.52
        r_outer = s * 0.34
        r_inner = s * 0.145
        star = QPainterPath()
        for i in range(10):
            angle = -math.pi / 2 + i * (math.pi / 5)
            r = r_outer if i % 2 == 0 else r_inner
            pt = QPointF(cx + r * math.cos(angle), cy + r * math.sin(angle))
            if i == 0:
                star.moveTo(pt)
            else:
                star.lineTo(pt)
        star.closeSubpath()
        p.drawPath(star)

    elif name == "new_tab":
        p.drawLine(QPointF(s * 0.50, s * 0.22), QPointF(s * 0.50, s * 0.78))
        p.drawLine(QPointF(s * 0.22, s * 0.50), QPointF(s * 0.78, s * 0.50))

    elif name == "history":
        p.drawEllipse(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64))
        hands = QPainterPath()
        hands.moveTo(s * 0.50, s * 0.32)
        hands.lineTo(s * 0.50, s * 0.52)
        hands.lineTo(s * 0.65, s * 0.60)
        p.drawPath(hands)

    elif name == "settings":
        cx, cy = s * 0.50, s * 0.50
        p.drawEllipse(QRectF(cx - s * 0.14, cy - s * 0.14, s * 0.28, s * 0.28))
        p.drawEllipse(QRectF(cx - s * 0.27, cy - s * 0.27, s * 0.54, s * 0.54))
        for i in range(8):
            angle = i * (math.pi / 4)
            p1 = QPointF(cx + s * 0.27 * math.cos(angle), cy + s * 0.27 * math.sin(angle))
            p2 = QPointF(cx + s * 0.36 * math.cos(angle), cy + s * 0.36 * math.sin(angle))
            p.drawLine(p1, p2)

    elif name == "update":
        # Download / Update arrow icon
        p.drawLine(QPointF(s * 0.50, s * 0.18), QPointF(s * 0.50, s * 0.66))
        chevron = QPainterPath()
        chevron.moveTo(s * 0.30, s * 0.48)
        chevron.lineTo(s * 0.50, s * 0.68)
        chevron.lineTo(s * 0.70, s * 0.48)
        p.drawPath(chevron)
        p.drawLine(QPointF(s * 0.24, s * 0.82), QPointF(s * 0.76, s * 0.82))

    elif name == "disguise":
        top_layer = QPolygonF(
            [
                QPointF(s * 0.50, s * 0.18),
                QPointF(s * 0.84, s * 0.36),
                QPointF(s * 0.50, s * 0.54),
                QPointF(s * 0.16, s * 0.36),
            ]
        )
        p.drawPolygon(top_layer)
        mid_layer = QPainterPath()
        mid_layer.moveTo(s * 0.16, s * 0.52)
        mid_layer.lineTo(s * 0.50, s * 0.70)
        mid_layer.lineTo(s * 0.84, s * 0.52)
        p.drawPath(mid_layer)

        bot_layer = QPainterPath()
        bot_layer.moveTo(s * 0.16, s * 0.66)
        bot_layer.lineTo(s * 0.50, s * 0.84)
        bot_layer.lineTo(s * 0.84, s * 0.66)
        p.drawPath(bot_layer)

    elif name == "shield_on":
        shield = QPainterPath()
        shield.moveTo(s * 0.50, s * 0.15)
        shield.lineTo(s * 0.80, s * 0.27)
        shield.quadTo(s * 0.80, s * 0.64, s * 0.50, s * 0.85)
        shield.quadTo(s * 0.20, s * 0.64, s * 0.20, s * 0.27)
        shield.closeSubpath()
        p.drawPath(shield)

        check = QPainterPath()
        check.moveTo(s * 0.37, s * 0.51)
        check.lineTo(s * 0.47, s * 0.61)
        check.lineTo(s * 0.65, s * 0.41)
        p.drawPath(check)

    elif name == "shield_off":
        shield = QPainterPath()
        shield.moveTo(s * 0.50, s * 0.15)
        shield.lineTo(s * 0.80, s * 0.27)
        shield.quadTo(s * 0.80, s * 0.64, s * 0.50, s * 0.85)
        shield.quadTo(s * 0.20, s * 0.64, s * 0.20, s * 0.27)
        shield.closeSubpath()
        p.drawPath(shield)
        p.drawLine(QPointF(s * 0.24, s * 0.24), QPointF(s * 0.76, s * 0.76))

    elif name == "search":
        p.drawEllipse(QRectF(s * 0.20, s * 0.20, s * 0.46, s * 0.46))
        p.drawLine(QPointF(s * 0.60, s * 0.60), QPointF(s * 0.80, s * 0.80))

    elif name == "close":
        p.drawLine(QPointF(s * 0.28, s * 0.28), QPointF(s * 0.72, s * 0.72))
        p.drawLine(QPointF(s * 0.72, s * 0.28), QPointF(s * 0.28, s * 0.72))

    elif name == "globe":
        p.drawEllipse(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64))
        p.drawEllipse(QRectF(s * 0.34, s * 0.18, s * 0.32, s * 0.64))
        p.drawLine(QPointF(s * 0.20, s * 0.50), QPointF(s * 0.80, s * 0.50))

    p.end()
    return QIcon(pixmap)


class WindowProtectionFilter(QObject):
    """
    Intercepts the Show event of popup menus (QMenu) and dialogs (QDialog)
    and applies WDA_EXCLUDEFROMCAPTURE without interfering with Chromium's
    internal D3D render widgets.
    """

    def __init__(self, browser_window: "StealthBrowser"):
        super().__init__()
        self.browser_window = browser_window

    def eventFilter(self, obj, event):
        try:
            if event.type() == QEvent.Type.Show and isinstance(obj, (QMenu, QDialog)):
                hwnd = int(obj.winId())
                if hwnd:
                    set_window_capture_protection(
                        hwnd, self.browser_window.capture_protected
                    )
        except Exception:
            pass
        return super().eventFilter(obj, event)


class BrowserPage(QWebEnginePage):
    """
    Custom QWebEnginePage that auto-grants clipboard and media/notification permissions.
    """

    def __init__(self, profile: QWebEngineProfile, parent=None):
        super().__init__(profile, parent)
        self.featurePermissionRequested.connect(self._on_feature_permission)

    def _on_feature_permission(self, security_origin: QUrl, feature: QWebEnginePage.Feature):
        self.setFeaturePermission(
            security_origin,
            feature,
            QWebEnginePage.PermissionPolicy.PermissionGrantedByUser,
        )


class BrowserTab(QWebEngineView):
    """
    Custom Chromium view that handles target="_blank" and window.open() links
    by opening them seamlessly inside a new browser tab.
    """

    def __init__(self, profile: QWebEngineProfile, main_window: "StealthBrowser"):
        super().__init__(main_window)
        self.main_window = main_window
        self._custom_page = BrowserPage(profile, self)
        self.setPage(self._custom_page)

        settings = self.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.AllowRunningInsecureContent, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.DnsPrefetchEnabled, True)

        self._custom_page.fullScreenRequested.connect(self.handle_fullscreen)

    def createWindow(self, _type):
        return self.main_window.add_new_tab(QUrl(), "Loading...")

    def handle_fullscreen(self, request):
        request.accept()
        if request.toggleOn():
            self.main_window.enter_html_fullscreen()
        else:
            self.main_window.exit_html_fullscreen()

    def cleanup(self):
        """Stops media playback and releases the underlying WebEnginePage cleanly."""
        try:
            self.stop()
            self.setUrl(QUrl("about:blank"))
            if self._custom_page:
                self._custom_page.deleteLater()
                self._custom_page = None
        except Exception:
            pass


class SettingsDialog(QDialog):
    """
    Firefox-styled Preferences, Update Checker & Stealth Settings dialog.
    """

    def __init__(self, browser_window: "StealthBrowser"):
        super().__init__(browser_window)
        self.browser_window = browser_window
        self.setWindowTitle(f"Browser Settings & Stealth Preferences (v{APP_VERSION})")
        self.resize(570, 580)
        self.setStyleSheet(
            """
            QDialog { background-color: #1C1B22; color: #FBFBFE; }
            QGroupBox {
                border: 1px solid #42414D;
                border-radius: 8px;
                margin-top: 12px;
                padding: 14px 12px 10px 12px;
                color: #00DDFF;
                font-weight: bold;
                font-size: 13px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 6px;
            }
            QLabel { color: #FBFBFE; font-size: 13px; }
            QLineEdit, QComboBox {
                background-color: #2B2A33;
                color: #FBFBFE;
                border: 1px solid #52525E;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 13px;
            }
            QCheckBox { color: #FBFBFE; font-size: 13px; spacing: 8px; }
            QPushButton {
                background-color: #42414D;
                color: #FBFBFE;
                border: none;
                border-radius: 6px;
                padding: 7px 16px;
                font-weight: 600;
                font-size: 13px;
            }
            QPushButton:hover { background-color: #52525E; }
            QPushButton#primaryBtn { background-color: #0060DF; color: #FFFFFF; }
            QPushButton#primaryBtn:hover { background-color: #0250BB; }
            QPushButton#dangerBtn { background-color: #C82333; color: #FFFFFF; }
            QPushButton#dangerBtn:hover { background-color: #DC3545; }
            """
        )

        cfg = self.browser_window.config
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # 1. Stealth & Disguise Section
        grp_stealth = QGroupBox("🛡️ Stealth && Taskbar Disguise")
        form_stealth = QFormLayout(grp_stealth)
        form_stealth.setSpacing(10)

        self.chk_stealth_startup = QCheckBox("Enable Anti-Capture (WDA_EXCLUDEFROMCAPTURE) on startup")
        self.chk_stealth_startup.setChecked(cfg.get("stealth_on_startup", True))
        form_stealth.addRow(self.chk_stealth_startup)

        self.chk_ghost_startup = QCheckBox("Start in Ghost Taskbar Mode (hide from Taskbar && Alt+Tab)")
        self.chk_ghost_startup.setChecked(cfg.get("ghost_taskbar_on_startup", False))
        form_stealth.addRow(self.chk_ghost_startup)

        self.cmb_disguise = QComboBox()
        for key, info in DISGUISE_PRESETS.items():
            self.cmb_disguise.addItem(info["label"], key)
        idx = self.cmb_disguise.findData(cfg.get("disguise_mode", "autocad"))
        if idx >= 0:
            self.cmb_disguise.setCurrentIndex(idx)
        form_stealth.addRow("Taskbar Icon && Title Preset:", self.cmb_disguise)

        opacity_row = QHBoxLayout()
        self.sld_opacity = QSlider(Qt.Orientation.Horizontal)
        self.sld_opacity.setRange(35, 100)
        cur_op = int(cfg.get("window_opacity", 100))
        self.sld_opacity.setValue(cur_op)
        self.lbl_opacity = QLabel(f"{cur_op}%")
        self.lbl_opacity.setMinimumWidth(42)
        self.sld_opacity.valueChanged.connect(self._on_opacity_preview)
        opacity_row.addWidget(self.sld_opacity)
        opacity_row.addWidget(self.lbl_opacity)
        form_stealth.addRow("Window Opacity:", opacity_row)

        layout.addWidget(grp_stealth)

        # 2. General & Navigation Section
        grp_gen = QGroupBox("🌐 General && Search Engine")
        form_gen = QFormLayout(grp_gen)
        form_gen.setSpacing(10)

        self.inp_home = QLineEdit(cfg.get("home_url", "https://www.google.com"))
        form_gen.addRow("Home Page URL:", self.inp_home)

        self.cmb_search = QComboBox()
        for name in SEARCH_ENGINES:
            self.cmb_search.addItem(name)
        s_idx = self.cmb_search.findText(cfg.get("search_engine", "Google"))
        if s_idx >= 0:
            self.cmb_search.setCurrentIndex(s_idx)
        form_gen.addRow("Default Search Engine:", self.cmb_search)

        self.cmb_zoom = QComboBox()
        for z in (75, 80, 90, 100, 110, 125, 150, 175, 200):
            self.cmb_zoom.addItem(f"{z}%", z)
        z_idx = self.cmb_zoom.findData(int(cfg.get("default_zoom", 100)))
        if z_idx >= 0:
            self.cmb_zoom.setCurrentIndex(z_idx)
        form_gen.addRow("Default Page Zoom:", self.cmb_zoom)

        self.chk_bookmarks_bar = QCheckBox("Show Bookmarks Toolbar")
        self.chk_bookmarks_bar.setChecked(cfg.get("show_bookmarks_bar", True))
        form_gen.addRow(self.chk_bookmarks_bar)

        layout.addWidget(grp_gen)

        # 3. Privacy, Updates & Data Management
        grp_priv = QGroupBox("🔒 Privacy, Updates && Browsing Data")
        priv_vbox = QVBoxLayout(grp_priv)
        priv_vbox.setSpacing(8)

        self.chk_auto_update = QCheckBox(f"Automatically check GitHub for updates on startup (Current: v{APP_VERSION})")
        self.chk_auto_update.setChecked(cfg.get("check_updates_on_startup", True))
        priv_vbox.addWidget(self.chk_auto_update)

        priv_layout = QHBoxLayout()
        btn_check_updates = QPushButton("🔄 Check for Updates")
        btn_check_updates.clicked.connect(lambda *_: self.browser_window.check_for_updates(manual=True))
        btn_clear_history = QPushButton("Clear History")
        btn_clear_history.clicked.connect(self._clear_history)
        btn_clear_cookies = QPushButton("Clear Cookies && Cache")
        btn_clear_cookies.setObjectName("dangerBtn")
        btn_clear_cookies.clicked.connect(self._clear_cookies_and_cache)

        priv_layout.addWidget(btn_check_updates)
        priv_layout.addWidget(btn_clear_history)
        priv_layout.addWidget(btn_clear_cookies)
        priv_layout.addStretch()
        priv_vbox.addLayout(priv_layout)
        layout.addWidget(grp_priv)

        layout.addStretch()

        # Bottom Action Buttons
        btn_box = QHBoxLayout()
        btn_box.addStretch()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Save && Apply")
        btn_save.setObjectName("primaryBtn")
        btn_save.clicked.connect(self.save_and_apply)
        btn_box.addWidget(btn_cancel)
        btn_box.addWidget(btn_save)
        layout.addLayout(btn_box)

    def _on_opacity_preview(self, value: int):
        self.lbl_opacity.setText(f"{value}%")
        self.browser_window.setWindowOpacity(value / 100.0)

    def _clear_history(self):
        self.browser_window.history.clear()
        self.browser_window.save_json(HISTORY_FILE, self.browser_window.history)
        self.browser_window.status.showMessage("Browsing history cleared.", 4000)

    def _clear_cookies_and_cache(self):
        self.browser_window.profile.cookieStore().deleteAllCookies()
        self.browser_window.profile.clearHttpCache()
        self.browser_window.status.showMessage("All cookies and HTTP cache cleared.", 4000)

    def save_and_apply(self):
        cfg = self.browser_window.config
        cfg["stealth_on_startup"] = self.chk_stealth_startup.isChecked()
        cfg["ghost_taskbar_on_startup"] = self.chk_ghost_startup.isChecked()
        cfg["disguise_mode"] = self.cmb_disguise.currentData()
        cfg["window_opacity"] = self.sld_opacity.value()
        cfg["home_url"] = self.inp_home.text().strip() or "https://www.google.com"
        cfg["search_engine"] = self.cmb_search.currentText()
        cfg["default_zoom"] = self.cmb_zoom.currentData()
        cfg["show_bookmarks_bar"] = self.chk_bookmarks_bar.isChecked()
        cfg["check_updates_on_startup"] = self.chk_auto_update.isChecked()

        self.browser_window.apply_settings()
        self.accept()


class StealthBrowser(QMainWindow):
    def __init__(self, app_icon: QIcon = None):
        super().__init__()
        DATA_DIR.mkdir(parents=True, exist_ok=True)

        self.config = {**DEFAULT_SETTINGS, **self.load_json(SETTINGS_FILE, default={})}

        self.disguise_mode = self.config.get("disguise_mode", "autocad")
        self.app_icon = app_icon or create_disguise_icon(self.disguise_mode)
        self.setWindowIcon(self.app_icon)

        self.taskbar_ghost_mode = bool(self.config.get("ghost_taskbar_on_startup", False))
        self.capture_protected = bool(self.config.get("stealth_on_startup", True))
        self._was_maximized = False
        self._update_thread = None
        self._latest_update_info = None

        # Pre-render Firefox Proton vector icons
        self.icon_back = create_firefox_icon("back")
        self.icon_forward = create_firefox_icon("forward")
        self.icon_reload = create_firefox_icon("reload")
        self.icon_home = create_firefox_icon("home")
        self.icon_bookmark = create_firefox_icon("bookmark")
        self.icon_new_tab = create_firefox_icon("new_tab")
        self.icon_history = create_firefox_icon("history")
        self.icon_settings = create_firefox_icon("settings")
        self.icon_update = create_firefox_icon("update", "#FFFFFF")
        self.icon_disguise = create_firefox_icon("disguise")
        self.icon_shield_on = create_firefox_icon("shield_on", "#FFFFFF")
        self.icon_shield_off = create_firefox_icon("shield_off", "#FFFFFF")
        self.icon_search = create_firefox_icon("search", "#9AA0A6")
        self.icon_close = create_firefox_icon("close")
        self.icon_globe = create_firefox_icon("globe", "#9AA0A6")

        self.resize(1280, 820)
        self.setWindowOpacity(max(0.35, min(1.0, self.config.get("window_opacity", 100) / 100.0)))

        # Persistent profile: saves cookies, login sessions, localStorage, and cache to disk
        profile_dir = DATA_DIR / "profile"
        cache_dir = DATA_DIR / "cache"
        profile_dir.mkdir(parents=True, exist_ok=True)
        cache_dir.mkdir(parents=True, exist_ok=True)

        self.profile = QWebEngineProfile("StealthProfile", self)
        self.profile.setPersistentStoragePath(str(profile_dir))
        self.profile.setCachePath(str(cache_dir))
        self.profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
        )
        self.profile.setHttpUserAgent(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        )
        self.profile.downloadRequested.connect(self.on_download_requested)

        self.bookmarks = self.load_json(
            BOOKMARKS_FILE,
            default=[
                {"title": "Google", "url": "https://www.google.com"},
                {"title": "YouTube", "url": "https://www.youtube.com"},
                {"title": "ChatGPT", "url": "https://chatgpt.com"},
                {"title": "GitHub", "url": "https://github.com"},
            ],
        )
        self.history = self.load_json(HISTORY_FILE, default=[])

        self._setup_ui()
        self._setup_shortcuts()
        self.set_disguise_title_mode(self.disguise_mode)

        if self.taskbar_ghost_mode:
            self.act_ghost_taskbar.setChecked(True)
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.Tool)
            self.btn_disguise.setText(" Ghost Taskbar")

        # Open initial tab
        home_url = self.config.get("home_url", "https://www.google.com")
        self.add_new_tab(QUrl(home_url), "New Tab")

        # Automatically check for updates on startup if enabled
        if self.config.get("check_updates_on_startup", True):
            QTimer.singleShot(2500, lambda: self.check_for_updates(manual=False))

    # -------------------------------------------------------------------------
    # User Interface Setup (Firefox Proton Dark Theme Style)
    # -------------------------------------------------------------------------
    def _setup_ui(self):
        self.setStyleSheet(
            """
            QMainWindow { background-color: #1C1B22; }
            QToolBar {
                background-color: #2B2A33;
                border-bottom: 1px solid #1C1B22;
                spacing: 5px;
                padding: 5px 8px;
            }
            QToolBar QToolButton {
                color: #FBFBFE;
                background: transparent;
                border-radius: 6px;
                padding: 5px;
            }
            QToolBar QToolButton:hover { background-color: #52525E; }
            QToolBar QToolButton:pressed { background-color: #5B5B66; }
            QLineEdit {
                background-color: #1C1B22;
                color: #FBFBFE;
                border: 1px solid #52525E;
                border-radius: 8px;
                padding: 6px 12px;
                font-size: 13px;
                selection-background-color: #0060DF;
            }
            QLineEdit:focus {
                border: 2px solid #00DDFF;
                background-color: #15141A;
            }
            QTabWidget::pane { border: 0; background-color: #1C1B22; }
            QTabBar { background-color: #1C1B22; }
            QTabBar::tab {
                background: transparent;
                color: #CFCFD8;
                padding: 7px 14px;
                margin: 4px 2px 4px 4px;
                border-radius: 8px;
                max-width: 220px;
                min-width: 110px;
            }
            QTabBar::tab:selected {
                background: #42414D;
                color: #FBFBFE;
                font-weight: 600;
            }
            QTabBar::tab:hover:!selected {
                background: #2B2A33;
                color: #FBFBFE;
            }
            QStatusBar { background-color: #1C1B22; color: #CFCFD8; }
            QMenu {
                background-color: #2B2A33;
                color: #FBFBFE;
                border: 1px solid #52525E;
                border-radius: 8px;
                padding: 6px;
            }
            QMenu::item { padding: 6px 22px; border-radius: 5px; }
            QMenu::item:selected { background-color: #52525E; }
            """
        )

        # 1. Main Navigation Toolbar
        self.nav_bar = QToolBar("Navigation")
        self.nav_bar.setMovable(False)
        self.nav_bar.setIconSize(QSize(18, 18))
        self.addToolBar(self.nav_bar)

        act_back = QAction(self.icon_back, "", self)
        act_back.setToolTip("Back (Alt+Left)")
        act_back.triggered.connect(lambda *_: self.current_browser().back() if self.current_browser() else None)
        self.nav_bar.addAction(act_back)

        act_forward = QAction(self.icon_forward, "", self)
        act_forward.setToolTip("Forward (Alt+Right)")
        act_forward.triggered.connect(lambda *_: self.current_browser().forward() if self.current_browser() else None)
        self.nav_bar.addAction(act_forward)

        act_reload = QAction(self.icon_reload, "", self)
        act_reload.setToolTip("Reload (F5 / Ctrl+R)")
        act_reload.triggered.connect(lambda *_: self.current_browser().reload() if self.current_browser() else None)
        self.nav_bar.addAction(act_reload)

        act_home = QAction(self.icon_home, "", self)
        act_home.setToolTip("Home")
        act_home.triggered.connect(
            lambda *_: self.current_browser().setUrl(QUrl(self.config.get("home_url", "https://www.google.com")))
            if self.current_browser()
            else None
        )
        self.nav_bar.addAction(act_home)

        # Address / Search Bar
        self.url_bar = QLineEdit()
        self.url_bar.setPlaceholderText(f"Search with {self.config.get('search_engine', 'Google')} or enter address")
        self.url_bar.returnPressed.connect(self.navigate_to_url)
        self.nav_bar.addWidget(self.url_bar)

        # Add Bookmark Button
        act_bookmark = QAction(self.icon_bookmark, "", self)
        act_bookmark.setToolTip("Bookmark this tab (Ctrl+D)")
        act_bookmark.triggered.connect(lambda *_: self.bookmark_current_page())
        self.nav_bar.addAction(act_bookmark)

        # New Tab Button
        act_new_tab = QAction(self.icon_new_tab, "", self)
        act_new_tab.setToolTip("Open a new tab (Ctrl+T)")
        act_new_tab.triggered.connect(
            lambda *_: self.add_new_tab(QUrl(self.config.get("home_url", "https://www.google.com")), "New Tab")
        )
        self.nav_bar.addAction(act_new_tab)

        # History Button
        act_history = QAction(self.icon_history, "", self)
        act_history.setToolTip("Browsing History (Ctrl+H)")
        act_history.triggered.connect(lambda *_: self.show_history_dialog())
        self.nav_bar.addAction(act_history)

        # Settings Button
        act_settings = QAction(self.icon_settings, "", self)
        act_settings.setToolTip("Settings & Stealth Preferences (Ctrl+,)")
        act_settings.triggered.connect(lambda *_: self.open_settings_dialog())
        self.nav_bar.addAction(act_settings)

        # Update Available Notification Button (hidden unless a newer release is found on GitHub)
        self.btn_update = QPushButton(" Update Available")
        self.btn_update.setIcon(self.icon_update)
        self.btn_update.setIconSize(QSize(16, 16))
        self.btn_update.setStyleSheet(
            "QPushButton { background-color: #0060DF; color: #FFFFFF; font-weight: 600; padding: 5px 10px; border-radius: 6px; }"
            "QPushButton:hover { background-color: #0250BB; }"
        )
        self.btn_update.clicked.connect(lambda *_: self.prompt_update_download())
        self.btn_update.hide()
        self.nav_bar.addWidget(self.btn_update)

        # Disguise / Taskbar Mode Menu Button
        self.btn_disguise = QToolButton(self)
        self.btn_disguise.setIcon(self.icon_disguise)
        self.btn_disguise.setText(" AutoCAD Mode")
        self.btn_disguise.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_disguise.setToolTip("Configure Taskbar Disguise & Ghost Mode")
        self.btn_disguise.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_disguise.setStyleSheet(
            "QToolButton { background-color: #42414D; color: #FBFBFE; font-weight: 600; padding: 5px 10px; border-radius: 6px; }"
            "QToolButton:hover { background-color: #52525E; }"
        )
        disguise_menu = QMenu(self)
        self.disguise_actions = {}
        for key, info in DISGUISE_PRESETS.items():
            act = disguise_menu.addAction(f"  Disguise: {info['label']}")
            act.triggered.connect(lambda *_, k=key: self.set_disguise_title_mode(k))
            self.disguise_actions[key] = act

        disguise_menu.addSeparator()
        self.act_ghost_taskbar = disguise_menu.addAction("👻 Hide Icon from Taskbar & Alt+Tab")
        self.act_ghost_taskbar.setCheckable(True)
        self.act_ghost_taskbar.triggered.connect(self.toggle_taskbar_ghost_mode)
        disguise_menu.addSeparator()
        act_check_upd = disguise_menu.addAction(f"🔄 Check for Updates (v{APP_VERSION})")
        act_check_upd.triggered.connect(lambda *_: self.check_for_updates(manual=True))
        act_open_prefs = disguise_menu.addAction("⚙️ Open Full Settings...")
        act_open_prefs.triggered.connect(lambda *_: self.open_settings_dialog())
        self.btn_disguise.setMenu(disguise_menu)
        self.nav_bar.addWidget(self.btn_disguise)

        # Stealth Toggle Button (Screen Capture Protection)
        self.btn_stealth = QPushButton(" Stealth: ON")
        self.btn_stealth.setIcon(self.icon_shield_on)
        self.btn_stealth.setIconSize(QSize(16, 16))
        self.btn_stealth.setCheckable(True)
        self.btn_stealth.setChecked(self.capture_protected)
        self.btn_stealth.setToolTip(
            "When ON, this window and its popups are invisible to screen capture, OBS, Discord, Veyon, and screenshots.\n"
            "Shortcut: Alt+Q to quickly minimize/restore."
        )
        self.btn_stealth.clicked.connect(lambda *_: self.toggle_capture_protection())
        self.nav_bar.addWidget(self.btn_stealth)

        self.addToolBarBreak()

        # 2. Bookmarks Toolbar
        self.bookmarks_bar = QToolBar("Bookmarks")
        self.bookmarks_bar.setMovable(False)
        self.bookmarks_bar.setIconSize(QSize(14, 14))
        self.addToolBar(self.bookmarks_bar)
        self.refresh_bookmarks_bar()
        if not self.config.get("show_bookmarks_bar", True):
            self.bookmarks_bar.hide()

        # 3. Find in Page Toolbar (Ctrl+F) - hidden by default
        self.find_bar = QToolBar("Find in Page")
        self.find_bar.setMovable(False)
        self.find_bar.setIconSize(QSize(16, 16))
        self.find_input = QLineEdit()
        self.find_input.setPlaceholderText("Find in page...")
        self.find_input.setMaximumWidth(280)
        self.find_input.textChanged.connect(self.find_in_page)
        self.find_input.returnPressed.connect(self.find_in_page)
        lbl_search = QLabel()
        lbl_search.setPixmap(self.icon_search.pixmap(18, 18))
        lbl_search.setContentsMargins(6, 0, 4, 0)
        self.find_bar.addWidget(lbl_search)
        self.find_bar.addWidget(self.find_input)
        btn_close_find = QAction(self.icon_close, "", self)
        btn_close_find.triggered.connect(lambda *_: self.close_find_bar())
        self.find_bar.addAction(btn_close_find)
        self.addToolBarBreak()
        self.addToolBar(self.find_bar)
        self.find_bar.hide()

        # 4. Central Tabbed Area
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setIconSize(QSize(16, 16))
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.on_tab_changed)
        self.setCentralWidget(self.tabs)

        # 5. Status Bar & Loading Progress
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumWidth(160)
        self.progress_bar.setMaximumHeight(10)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.hide()
        self.status.addPermanentWidget(self.progress_bar)

    def _setup_shortcuts(self):
        QShortcut(
            QKeySequence("Ctrl+T"),
            self,
            activated=lambda: self.add_new_tab(QUrl(self.config.get("home_url", "https://www.google.com"))),
        )
        QShortcut(QKeySequence("Ctrl+W"), self, activated=lambda: self.close_tab(self.tabs.currentIndex()))
        QShortcut(QKeySequence("Ctrl+R"), self, activated=lambda: self.current_browser().reload() if self.current_browser() else None)
        QShortcut(QKeySequence("F5"), self, activated=lambda: self.current_browser().reload() if self.current_browser() else None)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self.focus_url_bar)
        QShortcut(QKeySequence("Ctrl+D"), self, activated=self.bookmark_current_page)
        QShortcut(QKeySequence("Ctrl+H"), self, activated=self.show_history_dialog)
        QShortcut(QKeySequence("Ctrl+,"), self, activated=self.open_settings_dialog)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.open_find_bar)
        QShortcut(QKeySequence("Escape"), self, activated=self.on_escape_pressed)
        QShortcut(QKeySequence("Alt+Q"), self, activated=self.boss_key_minimize)
        QShortcut(QKeySequence("Ctrl++"), self, activated=lambda: self.zoom_page(0.1))
        QShortcut(QKeySequence("Ctrl+="), self, activated=lambda: self.zoom_page(0.1))
        QShortcut(QKeySequence("Ctrl+-"), self, activated=lambda: self.zoom_page(-0.1))
        QShortcut(QKeySequence("Ctrl+0"), self, activated=lambda: self.zoom_page(0.0, reset=True))

    # -------------------------------------------------------------------------
    # In-Browser GitHub Update Checker
    # -------------------------------------------------------------------------
    def check_for_updates(self, manual: bool = False):
        if self._update_thread and self._update_thread.isRunning():
            return
        if manual:
            self.status.showMessage("Checking GitHub for updates...", 3000)

        self._update_thread = UpdateCheckerThread()
        self._update_thread.update_found.connect(
            lambda ver, url, notes: self._on_update_found(ver, url, notes, manual)
        )
        if manual:
            self._update_thread.up_to_date.connect(self._on_up_to_date)
            self._update_thread.check_failed.connect(self._on_update_check_failed)
        self._update_thread.start()

    def _on_update_found(self, latest_ver: str, download_url: str, notes: str, manual: bool):
        self._latest_update_info = (latest_ver, download_url, notes)
        self.btn_update.setText(f" Update v{latest_ver}")
        self.btn_update.setToolTip(f"New version v{latest_ver} is available! Click to view & download.")
        self.btn_update.show()
        self.status.showMessage(f"New update available: v{latest_ver}!", 8000)
        if manual:
            self.prompt_update_download()

    def _on_up_to_date(self, current_ver: str):
        QMessageBox.information(
            self,
            "Up to Date",
            f"You are running the latest version of Stealth Browser (v{current_ver}).",
        )

    def _on_update_check_failed(self, err: str):
        QMessageBox.warning(
            self,
            "Update Check Failed",
            f"Could not check GitHub Releases:\n{err}",
        )

    def prompt_update_download(self):
        if not self._latest_update_info:
            self.add_new_tab(QUrl(GITHUB_RELEASES_PAGE), "GitHub Releases")
            return
        latest_ver, download_url, notes = self._latest_update_info
        short_notes = (notes[:450] + "...") if len(notes) > 450 else notes
        ans = QMessageBox.question(
            self,
            f"Update Available — v{latest_ver}",
            f"A new version of Stealth Browser (v{latest_ver}) is available on GitHub!\n"
            f"(Current version: v{APP_VERSION})\n\n"
            f"Release Notes:\n{short_notes}\n\n"
            f"Would you like to download the update now?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.add_new_tab(QUrl(download_url), f"Update v{latest_ver}")

    # -------------------------------------------------------------------------
    # Screen Capture Protection, Disguise & Settings Application
    # -------------------------------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        self.apply_protection()

    def apply_protection(self):
        hwnd = int(self.winId())
        ok = set_window_capture_protection(hwnd, self.capture_protected)
        if self.capture_protected and ok:
            self.btn_stealth.setIcon(self.icon_shield_on)
            self.btn_stealth.setText(" Stealth: ON")
            self.btn_stealth.setStyleSheet(
                "QPushButton { background-color: #1E7E34; color: #FFFFFF; font-weight: 600; padding: 5px 10px; border-radius: 6px; }"
                "QPushButton:hover { background-color: #218838; }"
            )
        else:
            self.btn_stealth.setIcon(self.icon_shield_off)
            self.btn_stealth.setText(" Stealth: OFF")
            self.btn_stealth.setStyleSheet(
                "QPushButton { background-color: #C82333; color: #FFFFFF; font-weight: 600; padding: 5px 10px; border-radius: 6px; }"
                "QPushButton:hover { background-color: #DC3545; }"
            )

    def toggle_capture_protection(self):
        self.capture_protected = self.btn_stealth.isChecked()
        self.apply_protection()

    def set_disguise_title_mode(self, mode: str):
        if mode not in DISGUISE_PRESETS:
            mode = "autocad"
        self.disguise_mode = mode
        self.config["disguise_mode"] = mode
        self.save_json(SETTINGS_FILE, self.config)

        for key, act in self.disguise_actions.items():
            prefix = "✓ " if key == mode else "   "
            act.setText(f"{prefix}Disguise: {DISGUISE_PRESETS[key]['label']}")

        self.app_icon = create_disguise_icon(mode)
        self.setWindowIcon(self.app_icon)
        if QApplication.instance():
            QApplication.instance().setWindowIcon(self.app_icon)

        short_names = {
            "autocad": " AutoCAD Mode",
            "excel": " Excel Mode",
            "vscode": " VS Code Mode",
            "notepad": " Notepad Mode",
            "dynamic": " Standard Mode",
        }
        if not self.taskbar_ghost_mode:
            self.btn_disguise.setText(short_names.get(mode, " Disguise"))

        self._refresh_window_title()

    def _refresh_window_title(self):
        preset = DISGUISE_PRESETS.get(self.disguise_mode, DISGUISE_PRESETS["autocad"])
        if preset["title"]:
            self.setWindowTitle(preset["title"])
        else:
            b = self.current_browser()
            title = b.title() if b else "New Tab"
            self.setWindowTitle(f"{title or 'New Tab'} — Mozilla Firefox")

    def toggle_taskbar_ghost_mode(self, checked: bool):
        self.taskbar_ghost_mode = checked
        was_max = self.isMaximized()
        geom = self.geometry()

        if checked:
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.Tool)
            self.btn_disguise.setText(" Ghost Taskbar")
        else:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.Tool)
            self.set_disguise_title_mode(self.disguise_mode)

        self.setWindowIcon(self.app_icon)
        self.setGeometry(geom)
        if was_max:
            self.showMaximized()
        else:
            self.show()

        QTimer.singleShot(30, self.apply_protection)

    def open_settings_dialog(self):
        old_opacity = self.windowOpacity()
        dlg = SettingsDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            self.setWindowOpacity(old_opacity)

    def apply_settings(self):
        self.save_json(SETTINGS_FILE, self.config)
        self.setWindowOpacity(max(0.35, min(1.0, self.config.get("window_opacity", 100) / 100.0)))
        self.url_bar.setPlaceholderText(
            f"Search with {self.config.get('search_engine', 'Google')} or enter address"
        )
        self.bookmarks_bar.setVisible(bool(self.config.get("show_bookmarks_bar", True)))
        self.set_disguise_title_mode(self.config.get("disguise_mode", "autocad"))

        default_zoom = self.config.get("default_zoom", 100) / 100.0
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if w:
                w.setZoomFactor(default_zoom)

        self.status.showMessage("Settings saved and applied.", 3000)

    def boss_key_minimize(self):
        if self.isMinimized():
            self.showNormal()
            self.activateWindow()
        else:
            self.showMinimized()

    def on_escape_pressed(self):
        if self.find_bar.isVisible():
            self.close_find_bar()
        elif self.isFullScreen():
            self.exit_html_fullscreen()

    # -------------------------------------------------------------------------
    # Tab & Navigation Management
    # -------------------------------------------------------------------------
    def add_new_tab(self, qurl: QUrl = None, label: str = "New Tab") -> BrowserTab:
        browser = BrowserTab(self.profile, self)
        browser.setZoomFactor(self.config.get("default_zoom", 100) / 100.0)
        if qurl and not qurl.isEmpty():
            browser.setUrl(qurl)

        i = self.tabs.addTab(browser, self.icon_globe, label)
        self.tabs.setCurrentIndex(i)

        browser.urlChanged.connect(lambda q, b=browser: self.on_url_changed(q, b))
        browser.titleChanged.connect(lambda title, b=browser: self.on_title_changed(title, b))
        browser.iconChanged.connect(lambda icon, b=browser: self.on_icon_changed(icon, b))
        browser.loadStarted.connect(lambda b=browser: self.progress_bar.show() if b == self.current_browser() else None)
        browser.loadProgress.connect(lambda val, b=browser: self.progress_bar.setValue(val) if b == self.current_browser() else None)
        browser.loadFinished.connect(lambda _, b=browser: self.on_load_finished(b))
        browser.page().linkHovered.connect(lambda link: self.status.showMessage(link, 3000))

        return browser

    def current_browser(self) -> BrowserTab:
        return self.tabs.currentWidget()

    def close_tab(self, index: int):
        if index < 0 or index >= self.tabs.count():
            return
        if self.tabs.count() <= 1:
            self.current_browser().setUrl(QUrl(self.config.get("home_url", "https://www.google.com")))
            return
        widget: BrowserTab = self.tabs.widget(index)
        self.tabs.removeTab(index)
        if widget:
            widget.cleanup()
            widget.deleteLater()

    def on_tab_changed(self, index: int):
        browser = self.current_browser()
        if browser:
            self.update_urlbar(browser.url(), browser)
            self._refresh_window_title()

    def on_title_changed(self, title: str, browser: BrowserTab):
        idx = self.tabs.indexOf(browser)
        if idx != -1:
            short_title = (title[:26] + "…") if len(title) > 26 else (title or "Tab")
            self.tabs.setTabText(idx, short_title)
            self.tabs.setTabToolTip(idx, title)
        if browser == self.current_browser():
            self._refresh_window_title()

    def on_icon_changed(self, icon: QIcon, browser: BrowserTab):
        idx = self.tabs.indexOf(browser)
        if idx != -1:
            self.tabs.setTabIcon(idx, icon if not icon.isNull() else self.icon_globe)

    def on_url_changed(self, q: QUrl, browser: BrowserTab):
        self.update_urlbar(q, browser)

    def on_load_finished(self, browser: BrowserTab):
        if browser == self.current_browser():
            self.progress_bar.hide()
        url_str = browser.url().toString()
        title = browser.title() or url_str
        if url_str and not url_str.startswith("about:"):
            self.record_history(title, url_str)

    def navigate_to_url(self):
        text = self.url_bar.text().strip()
        if not text:
            return
        if ("." in text or text.startswith("localhost")) and " " not in text:
            if not text.startswith(("http://", "https://", "file://")):
                text = "https://" + text
            q = QUrl(text)
        else:
            engine_name = self.config.get("search_engine", "Google")
            base_search = SEARCH_ENGINES.get(engine_name, SEARCH_ENGINES["Google"])
            q = QUrl(f"{base_search}{quote_plus(text)}")

        if self.current_browser():
            self.current_browser().setUrl(q)

    def update_urlbar(self, q: QUrl, browser: BrowserTab = None):
        if browser != self.current_browser():
            return
        if self.url_bar.hasFocus():
            return
        self.url_bar.setText(q.toString())
        self.url_bar.setCursorPosition(0)

    def focus_url_bar(self):
        self.url_bar.setFocus()
        self.url_bar.selectAll()

    def zoom_page(self, delta: float, reset: bool = False):
        b = self.current_browser()
        if not b:
            return
        if reset:
            b.setZoomFactor(self.config.get("default_zoom", 100) / 100.0)
        else:
            b.setZoomFactor(max(0.25, min(5.0, b.zoomFactor() + delta)))
        self.status.showMessage(f"Zoom: {int(b.zoomFactor() * 100)}%", 2000)

    # -------------------------------------------------------------------------
    # Find in Page (Ctrl+F) & HTML5 Fullscreen
    # -------------------------------------------------------------------------
    def open_find_bar(self):
        self.find_bar.show()
        self.find_input.setFocus()
        self.find_input.selectAll()

    def close_find_bar(self):
        self.find_bar.hide()
        if self.current_browser():
            self.current_browser().findText("")

    def find_in_page(self):
        if self.current_browser():
            self.current_browser().findText(self.find_input.text())

    def enter_html_fullscreen(self):
        self._was_maximized = self.isMaximized()
        self.nav_bar.hide()
        self.bookmarks_bar.hide()
        self.tabs.tabBar().hide()
        self.status.hide()
        self.showFullScreen()
        QTimer.singleShot(50, self.apply_protection)

    def exit_html_fullscreen(self):
        self.nav_bar.show()
        if self.config.get("show_bookmarks_bar", True):
            self.bookmarks_bar.show()
        self.tabs.tabBar().show()
        self.status.show()
        if self._was_maximized:
            self.showMaximized()
        else:
            self.showNormal()
        QTimer.singleShot(50, self.apply_protection)

    # -------------------------------------------------------------------------
    # Bookmarks & Browsing History
    # -------------------------------------------------------------------------
    def refresh_bookmarks_bar(self):
        self.bookmarks_bar.clear()
        for idx, bm in enumerate(self.bookmarks):
            btn = QPushButton(bm["title"])
            btn.setIcon(self.icon_globe)
            btn.setIconSize(QSize(14, 14))
            btn.setToolTip(bm["url"])
            btn.setFlat(True)
            btn.setStyleSheet(
                "QPushButton { color: #CFCFD8; padding: 4px 8px; border-radius: 5px; font-size: 12px; }"
                "QPushButton:hover { background-color: #52525E; color: #FBFBFE; }"
            )
            url_str = bm["url"]
            btn.clicked.connect(
                lambda *_, u=url_str: self.current_browser().setUrl(QUrl(u))
                if self.current_browser()
                else None
            )
            btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            btn.customContextMenuRequested.connect(
                lambda pos, i=idx, b=btn: self.bookmark_context_menu(b.mapToGlobal(pos), i)
            )
            self.bookmarks_bar.addWidget(btn)

    def bookmark_current_page(self):
        b = self.current_browser()
        if not b:
            return
        url = b.url().toString()
        default_title = b.title() or url
        title, ok = QInputDialog.getText(
            self, "Add Bookmark", "Bookmark name:", text=default_title
        )
        if ok and title.strip():
            self.bookmarks.append({"title": title.strip(), "url": url})
            self.save_json(BOOKMARKS_FILE, self.bookmarks)
            self.refresh_bookmarks_bar()

    def bookmark_context_menu(self, global_pos, index: int):
        menu = QMenu(self)
        act_open_new = menu.addAction("Open in new tab")
        act_delete = menu.addAction("Remove bookmark")
        chosen = menu.exec(global_pos)
        if chosen == act_open_new:
            self.add_new_tab(QUrl(self.bookmarks[index]["url"]), self.bookmarks[index]["title"])
        elif chosen == act_delete:
            self.bookmarks.pop(index)
            self.save_json(BOOKMARKS_FILE, self.bookmarks)
            self.refresh_bookmarks_bar()

    def record_history(self, title: str, url: str):
        entry = {
            "title": title,
            "url": url,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        if not self.history or self.history[0].get("url") != url:
            self.history.insert(0, entry)
            self.history = self.history[:500]
            self.save_json(HISTORY_FILE, self.history)

    def show_history_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Browsing History")
        dlg.resize(650, 450)
        layout = QVBoxLayout(dlg)

        list_widget = QListWidget()
        for item in self.history:
            lw_item = QListWidgetItem(f"[{item['time']}]  {item['title']}  —  {item['url']}")
            lw_item.setData(Qt.ItemDataRole.UserRole, item["url"])
            list_widget.addItem(lw_item)

        def open_selected(lw_item):
            url = lw_item.data(Qt.ItemDataRole.UserRole)
            self.add_new_tab(QUrl(url))
            dlg.accept()

        list_widget.itemDoubleClicked.connect(open_selected)
        layout.addWidget(list_widget)

        btn_row = QHBoxLayout()
        btn_clear = QPushButton("Clear Browsing History")

        def clear_hist():
            self.history.clear()
            self.save_json(HISTORY_FILE, self.history)
            list_widget.clear()

        btn_clear.clicked.connect(clear_hist)
        btn_row.addWidget(btn_clear)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        dlg.exec()

    # -------------------------------------------------------------------------
    # Download Manager
    # -------------------------------------------------------------------------
    def on_download_requested(self, download: QWebEngineDownloadRequest):
        default_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        default_path = os.path.join(default_dir, download.downloadFileName())
        save_path, _ = QFileDialog.getSaveFileName(self, "Save File", default_path)
        if not save_path:
            download.cancel()
            return

        download.setDownloadDirectory(os.path.dirname(save_path))
        download.setDownloadFileName(os.path.basename(save_path))
        download.accept()

        self.status.showMessage(f"Downloading: {os.path.basename(save_path)}...")
        download.isFinishedChanged.connect(
            lambda: self.status.showMessage(f"Download complete: {save_path}", 6000)
        )

    # -------------------------------------------------------------------------
    # Clean Shutdown (prevents background audio & flushes profile cookies)
    # -------------------------------------------------------------------------
    def closeEvent(self, event):
        while self.tabs.count() > 0:
            widget: BrowserTab = self.tabs.widget(0)
            self.tabs.removeTab(0)
            if widget:
                widget.cleanup()
                widget.deleteLater()
        super().closeEvent(event)

    # -------------------------------------------------------------------------
    # JSON Persistence Helpers
    # -------------------------------------------------------------------------
    @staticmethod
    def load_json(path: Path, default):
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                return default
        return default

    @staticmethod
    def save_json(path: Path, data):
        try:
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass


if __name__ == "__main__":
    saved_cfg = StealthBrowser.load_json(SETTINGS_FILE, default={})
    initial_preset = saved_cfg.get("disguise_mode", "autocad")
    preset_info = DISGUISE_PRESETS.get(initial_preset, DISGUISE_PRESETS["autocad"])
    set_process_app_id(preset_info["app_id"])

    app = QApplication(sys.argv)
    initial_icon = create_disguise_icon(initial_preset)
    app.setWindowIcon(initial_icon)

    window = StealthBrowser(initial_icon)

    # Global event filter protecting context menus and secondary dialogs
    protection_filter = WindowProtectionFilter(window)
    app.installEventFilter(protection_filter)

    window.show()
    sys.exit(app.exec())
