import ctypes
import json
import math
import os
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

# Must be configured before importing PyQt6 WebEngine to prevent Chromium sandbox
# breakpoint (0x80000003) on Windows 11 + Python 3.13
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox")

from PyQt6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, QStandardPaths, Qt, QTimer, QUrl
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
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QProgressBar,
    QPushButton,
    QStatusBar,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

# Win32 Constants
WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011
GA_ROOT = 2

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "user_data"
BOOKMARKS_FILE = DATA_DIR / "bookmarks.json"
HISTORY_FILE = DATA_DIR / "history.json"


def set_process_app_id(app_id: str = "Autodesk.AutoCAD.2026.Stealth") -> None:
    """
    Sets the explicit AppUserModelID on Windows so the taskbar displays our custom
    disguise icon (e.g., AutoCAD) instead of grouping under the default Python icon.
    Must be called before QMainWindow is shown.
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


def create_autocad_icon() -> QIcon:
    """
    Programmatically renders a crisp, multi-resolution AutoCAD-inspired crimson 'A'
    icon for the Windows Taskbar, Alt+Tab switcher, and window title bar.
    """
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

        # Deep crimson / AutoCAD red 3D gradient background badge
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor("#E51937"))
        grad.setColorAt(0.55, QColor("#B80F28"))
        grad.setColorAt(1.0, QColor("#7A0617"))

        painter.setPen(QPen(QColor("#FF4D67"), max(1.0, s * 0.03)))
        painter.setBrush(grad)
        radius = s * 0.18
        painter.drawRoundedRect(rect, radius, radius)

        # Subtle CAD technical grid lines inside badge
        grid_pen = QPen(QColor(255, 255, 255, 32), max(1.0, s * 0.015))
        painter.setPen(grid_pen)
        painter.drawLine(QPointF(s * 0.2, s * 0.5), QPointF(s * 0.8, s * 0.5))
        painter.drawLine(QPointF(s * 0.5, s * 0.2), QPointF(s * 0.5, s * 0.8))

        # Geometric architectural 'A' ribbon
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

        # Right-side 3D bevel shading on the 'A'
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
        # Firefox left arrow: horizontal shaft + 45-degree rounded chevron
        p.drawLine(QPointF(s * 0.78, s * 0.50), QPointF(s * 0.22, s * 0.50))
        chevron = QPainterPath()
        chevron.moveTo(s * 0.46, s * 0.24)
        chevron.lineTo(s * 0.20, s * 0.50)
        chevron.lineTo(s * 0.46, s * 0.76)
        p.drawPath(chevron)

    elif name == "forward":
        # Firefox right arrow
        p.drawLine(QPointF(s * 0.22, s * 0.50), QPointF(s * 0.78, s * 0.50))
        chevron = QPainterPath()
        chevron.moveTo(s * 0.54, s * 0.24)
        chevron.lineTo(s * 0.80, s * 0.50)
        chevron.lineTo(s * 0.54, s * 0.76)
        p.drawPath(chevron)

    elif name == "reload":
        # Firefox circular reload arc + crisp top-right arrowhead
        rect = QRectF(s * 0.20, s * 0.20, s * 0.60, s * 0.60)
        # Qt angles are in 1/16th of a degree, counter-clockwise from 3 o'clock
        p.drawArc(rect, 35 * 16, 295 * 16)
        arrow = QPainterPath()
        arrow.moveTo(s * 0.62, s * 0.17)
        arrow.lineTo(s * 0.80, s * 0.34)
        arrow.lineTo(s * 0.61, s * 0.37)
        p.drawPath(arrow)

    elif name == "home":
        # Firefox minimalist house outline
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
        # Firefox 5-point star outline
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
        # Firefox crisp '+' icon
        p.drawLine(QPointF(s * 0.50, s * 0.22), QPointF(s * 0.50, s * 0.78))
        p.drawLine(QPointF(s * 0.22, s * 0.50), QPointF(s * 0.78, s * 0.50))

    elif name == "history":
        # Firefox history clock icon
        p.drawEllipse(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64))
        hands = QPainterPath()
        hands.moveTo(s * 0.50, s * 0.32)
        hands.lineTo(s * 0.50, s * 0.52)
        hands.lineTo(s * 0.65, s * 0.60)
        p.drawPath(hands)

    elif name == "disguise":
        # Firefox-style layered mask / CAD compass icon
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
        # Firefox privacy shield with checkmark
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
        # Shield with diagonal slash (Stealth OFF)
        shield = QPainterPath()
        shield.moveTo(s * 0.50, s * 0.15)
        shield.lineTo(s * 0.80, s * 0.27)
        shield.quadTo(s * 0.80, s * 0.64, s * 0.50, s * 0.85)
        shield.quadTo(s * 0.20, s * 0.64, s * 0.20, s * 0.27)
        shield.closeSubpath()
        p.drawPath(shield)
        p.drawLine(QPointF(s * 0.24, s * 0.24), QPointF(s * 0.76, s * 0.76))

    elif name == "search":
        # Firefox magnifying glass
        p.drawEllipse(QRectF(s * 0.20, s * 0.20, s * 0.46, s * 0.46))
        p.drawLine(QPointF(s * 0.60, s * 0.60), QPointF(s * 0.80, s * 0.80))

    elif name == "close":
        # Crisp close 'X'
        p.drawLine(QPointF(s * 0.28, s * 0.28), QPointF(s * 0.72, s * 0.72))
        p.drawLine(QPointF(s * 0.72, s * 0.28), QPointF(s * 0.28, s * 0.72))

    elif name == "globe":
        # Default tab globe icon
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


class StealthBrowser(QMainWindow):
    DISGUISE_TITLES = {
        "autocad": "Autodesk AutoCAD 2026 - [Drawing1.dwg]",
        "dynamic": None,
    }

    def __init__(self, app_icon: QIcon):
        super().__init__()
        DATA_DIR.mkdir(parents=True, exist_ok=True)

        self.app_icon = app_icon
        self.setWindowIcon(self.app_icon)

        self.disguise_mode = "autocad"
        self.taskbar_ghost_mode = False
        self.capture_protected = True
        self._was_maximized = False

        # Pre-render Firefox Proton vector icons
        self.icon_back = create_firefox_icon("back")
        self.icon_forward = create_firefox_icon("forward")
        self.icon_reload = create_firefox_icon("reload")
        self.icon_home = create_firefox_icon("home")
        self.icon_bookmark = create_firefox_icon("bookmark")
        self.icon_new_tab = create_firefox_icon("new_tab")
        self.icon_history = create_firefox_icon("history")
        self.icon_disguise = create_firefox_icon("disguise")
        self.icon_shield_on = create_firefox_icon("shield_on", "#FFFFFF")
        self.icon_shield_off = create_firefox_icon("shield_off", "#FFFFFF")
        self.icon_search = create_firefox_icon("search", "#9AA0A6")
        self.icon_close = create_firefox_icon("close")
        self.icon_globe = create_firefox_icon("globe", "#9AA0A6")

        self.setWindowTitle(self.DISGUISE_TITLES["autocad"])
        self.resize(1280, 820)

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

        # Open initial tab
        self.add_new_tab(QUrl("https://www.google.com"), "New Tab")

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
            lambda *_: self.current_browser().setUrl(QUrl("https://www.google.com"))
            if self.current_browser()
            else None
        )
        self.nav_bar.addAction(act_home)

        # Address / Search Bar
        self.url_bar = QLineEdit()
        self.url_bar.setPlaceholderText("Search with Google or enter address")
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
        act_new_tab.triggered.connect(lambda *_: self.add_new_tab(QUrl("https://www.google.com"), "New Tab"))
        self.nav_bar.addAction(act_new_tab)

        # History Button
        act_history = QAction(self.icon_history, "", self)
        act_history.setToolTip("Browsing History (Ctrl+H)")
        act_history.triggered.connect(lambda *_: self.show_history_dialog())
        self.nav_bar.addAction(act_history)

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
        self.act_disguise_cad = disguise_menu.addAction("✓ Taskbar Title: Autodesk AutoCAD 2026")
        self.act_disguise_cad.triggered.connect(lambda *_: self.set_disguise_title_mode("autocad"))
        self.act_disguise_dyn = disguise_menu.addAction("  Taskbar Title: Normal Browser Title")
        self.act_disguise_dyn.triggered.connect(lambda *_: self.set_disguise_title_mode("dynamic"))
        disguise_menu.addSeparator()
        self.act_ghost_taskbar = disguise_menu.addAction("👻 Hide Icon from Taskbar & Alt+Tab")
        self.act_ghost_taskbar.setCheckable(True)
        self.act_ghost_taskbar.triggered.connect(self.toggle_taskbar_ghost_mode)
        self.btn_disguise.setMenu(disguise_menu)
        self.nav_bar.addWidget(self.btn_disguise)

        # Stealth Toggle Button (Screen Capture Protection)
        self.btn_stealth = QPushButton(" Stealth: ON")
        self.btn_stealth.setIcon(self.icon_shield_on)
        self.btn_stealth.setIconSize(QSize(16, 16))
        self.btn_stealth.setCheckable(True)
        self.btn_stealth.setChecked(True)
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
        QShortcut(QKeySequence("Ctrl+T"), self, activated=lambda: self.add_new_tab(QUrl("https://www.google.com")))
        QShortcut(QKeySequence("Ctrl+W"), self, activated=lambda: self.close_tab(self.tabs.currentIndex()))
        QShortcut(QKeySequence("Ctrl+R"), self, activated=lambda: self.current_browser().reload() if self.current_browser() else None)
        QShortcut(QKeySequence("F5"), self, activated=lambda: self.current_browser().reload() if self.current_browser() else None)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self.focus_url_bar)
        QShortcut(QKeySequence("Ctrl+D"), self, activated=self.bookmark_current_page)
        QShortcut(QKeySequence("Ctrl+H"), self, activated=self.show_history_dialog)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.open_find_bar)
        QShortcut(QKeySequence("Escape"), self, activated=self.on_escape_pressed)
        QShortcut(QKeySequence("Alt+Q"), self, activated=self.boss_key_minimize)
        QShortcut(QKeySequence("Ctrl++"), self, activated=lambda: self.zoom_page(0.1))
        QShortcut(QKeySequence("Ctrl+="), self, activated=lambda: self.zoom_page(0.1))
        QShortcut(QKeySequence("Ctrl+-"), self, activated=lambda: self.zoom_page(-0.1))
        QShortcut(QKeySequence("Ctrl+0"), self, activated=lambda: self.zoom_page(0.0, reset=True))

    # -------------------------------------------------------------------------
    # Screen Capture Protection & Disguise Features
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
        self.disguise_mode = mode
        if mode == "autocad":
            self.act_disguise_cad.setText("✓ Taskbar Title: Autodesk AutoCAD 2026")
            self.act_disguise_dyn.setText("  Taskbar Title: Normal Browser Title")
        else:
            self.act_disguise_cad.setText("  Taskbar Title: Autodesk AutoCAD 2026")
            self.act_disguise_dyn.setText("✓ Taskbar Title: Normal Browser Title")
        self._refresh_window_title()

    def _refresh_window_title(self):
        if self.disguise_mode == "autocad":
            self.setWindowTitle(self.DISGUISE_TITLES["autocad"])
        else:
            b = self.current_browser()
            title = b.title() if b else "New Tab"
            self.setWindowTitle(f"{title or 'New Tab'} — Mozilla Firefox")

    def toggle_taskbar_ghost_mode(self, checked: bool):
        """
        When enabled, applies Qt.WindowType.Tool so the window disappears from the
        Windows Taskbar and Alt+Tab switcher while remaining usable on screen.
        """
        self.taskbar_ghost_mode = checked
        was_max = self.isMaximized()
        geom = self.geometry()

        if checked:
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.Tool)
            self.btn_disguise.setText(" Ghost Taskbar")
        else:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.Tool)
            self.btn_disguise.setText(" AutoCAD Mode")

        self.setWindowIcon(self.app_icon)
        self.setGeometry(geom)
        if was_max:
            self.showMaximized()
        else:
            self.show()

        # Re-apply capture protection after Qt recreates the native HWND
        QTimer.singleShot(30, self.apply_protection)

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
            self.current_browser().setUrl(QUrl("https://www.google.com"))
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
            q = QUrl(f"https://www.google.com/search?q={quote_plus(text)}")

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
            b.setZoomFactor(1.0)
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
    # Must be set before QApplication is initialized so Windows Taskbar uses our custom icon
    set_process_app_id("Autodesk.AutoCAD.2026.Stealth")

    app = QApplication(sys.argv)
    autocad_icon = create_autocad_icon()
    app.setWindowIcon(autocad_icon)

    window = StealthBrowser(autocad_icon)

    # Global event filter protecting context menus and secondary dialogs
    protection_filter = WindowProtectionFilter(window)
    app.installEventFilter(protection_filter)

    window.show()
    sys.exit(app.exec())
