import ctypes
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QEvent, QObject, QStandardPaths, Qt, QUrl
from PyQt6.QtGui import QAction, QIcon, QKeySequence, QShortcut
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
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStatusBar,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

# Costanti Win32 per SetWindowDisplayAffinity
WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "user_data"
BOOKMARKS_FILE = DATA_DIR / "bookmarks.json"
HISTORY_FILE = DATA_DIR / "history.json"


def set_window_capture_protection(hwnd: int, enable: bool = True) -> bool:
    """
    Applica o rimuove WDA_EXCLUDEFROMCAPTURE su qualsiasi HWND del processo corrente.
    """
    if sys.platform != "win32" or not hwnd:
        return False
    affinity = WDA_EXCLUDEFROMCAPTURE if enable else WDA_NONE
    res = ctypes.windll.user32.SetWindowDisplayAffinity(int(hwnd), affinity)
    return bool(res)


class WindowProtectionFilter(QObject):
    """
    Intercetta l'apertura di qualsiasi finestra, menu contestuale (tasto destro),
    tendina o finestra di dialogo del browser e applica automaticamente
    WDA_EXCLUDEFROMCAPTURE così nemmeno i menu a tendina vengono catturati.
    """

    def __init__(self, browser_window):
        super().__init__()
        self.browser_window = browser_window

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Show and isinstance(obj, QWidget):
            if obj.isWindow() and obj.winId():
                set_window_capture_protection(
                    int(obj.winId()), self.browser_window.capture_protected
                )
        return super().eventFilter(obj, event)


class BrowserTab(QWebEngineView):
    """
    Vista Chromium personalizzata che gestisce l'apertura di link target="_blank"
    e window.open() aprendoli in una nuova scheda del browser.
    """

    def __init__(self, profile: QWebEngineProfile, main_window: "StealthBrowser"):
        super().__init__()
        self.main_window = main_window
        page = QWebEnginePage(profile, self)
        self.setPage(page)

        # Abilita tutte le funzionalità di un browser moderno
        settings = self.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.AllowRunningInsecureContent, True)

        page.fullScreenRequested.connect(self.handle_fullscreen)

    def createWindow(self, _type):
        # Quando un sito apre un popup o un link in una nuova scheda (target="_blank")
        return self.main_window.add_new_tab(QUrl(), "Caricamento...")

    def handle_fullscreen(self, request):
        request.accept()
        if request.toggleOn():
            self.main_window.enter_html_fullscreen()
        else:
            self.main_window.exit_html_fullscreen()


class StealthBrowser(QMainWindow):
    def __init__(self):
        super().__init__()
        DATA_DIR.mkdir(parents=True, exist_ok=True)

        self.setWindowTitle("Chrome")
        self.resize(1280, 820)
        self.capture_protected = True
        self._was_maximized = False

        # Profilo persistente: salva cookie, login, sessioni e cache su disco
        self.profile = QWebEngineProfile("DefaultProfile", self)
        self.profile.setPersistentStoragePath(str(DATA_DIR / "profile"))
        self.profile.setCachePath(str(DATA_DIR / "cache"))
        self.profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
        )
        # User-Agent standard di Google Chrome per massima compatibilità coi siti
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
                {"title": "Wikipedia", "url": "https://it.wikipedia.org"},
            ],
        )
        self.history = self.load_json(HISTORY_FILE, default=[])

        self._setup_ui()
        self._setup_shortcuts()

        # Apri la scheda iniziale
        self.add_new_tab(QUrl("https://www.google.com"), "Nuova scheda")

    # -------------------------------------------------------------------------
    # Configurazione Interfaccia Utente
    # -------------------------------------------------------------------------
    def _setup_ui(self):
        self.setStyleSheet(
            """
            QMainWindow { background-color: #202124; }
            QToolBar {
                background-color: #292a2d;
                border-bottom: 1px solid #3c4043;
                spacing: 6px;
                padding: 4px 6px;
            }
            QToolBar QToolButton {
                color: #e8eaed;
                background: transparent;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 13px;
            }
            QToolBar QToolButton:hover { background-color: #3c4043; }
            QLineEdit {
                background-color: #202124;
                color: #e8eaed;
                border: 1px solid #5f6368;
                border-radius: 14px;
                padding: 5px 14px;
                font-size: 13px;
                selection-background-color: #1a73e8;
            }
            QLineEdit:focus { border: 1px solid #8ab4f8; }
            QTabWidget::pane { border: 0; }
            QTabBar::tab {
                background: #292a2d;
                color: #9aa0a6;
                padding: 7px 14px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                margin-right: 2px;
                max-width: 220px;
                min-width: 100px;
            }
            QTabBar::tab:selected {
                background: #35363a;
                color: #e8eaed;
                font-weight: bold;
            }
            QTabBar::tab:hover { background: #323336; color: #e8eaed; }
            QStatusBar { background-color: #292a2d; color: #9aa0a6; }
            """
        )

        # 1. Barra di navigazione principale
        self.nav_bar = QToolBar("Navigazione")
        self.nav_bar.setMovable(False)
        self.addToolBar(self.nav_bar)

        act_back = QAction("◀", self)
        act_back.setToolTip("Indietro (Alt+Freccia Sinistra)")
        act_back.triggered.connect(lambda: self.current_browser().back() if self.current_browser() else None)
        self.nav_bar.addAction(act_back)

        act_forward = QAction("▶", self)
        act_forward.setToolTip("Avanti (Alt+Freccia Destra)")
        act_forward.triggered.connect(lambda: self.current_browser().forward() if self.current_browser() else None)
        self.nav_bar.addAction(act_forward)

        act_reload = QAction("⟳", self)
        act_reload.setToolTip("Ricarica (F5 / Ctrl+R)")
        act_reload.triggered.connect(lambda: self.current_browser().reload() if self.current_browser() else None)
        self.nav_bar.addAction(act_reload)

        act_home = QAction("🏠", self)
        act_home.setToolTip("Pagina iniziale")
        act_home.triggered.connect(lambda: self.current_browser().setUrl(QUrl("https://www.google.com")))
        self.nav_bar.addAction(act_home)

        # Barra indirizzi / ricerca
        self.url_bar = QLineEdit()
        self.url_bar.setPlaceholderText("Cerca su Google o digita un URL...")
        self.url_bar.returnPressed.connect(self.navigate_to_url)
        self.nav_bar.addWidget(self.url_bar)

        # Pulsante Aggiungi ai Preferiti
        act_bookmark = QAction("★", self)
        act_bookmark.setToolTip("Aggiungi scheda corrente ai Preferiti (Ctrl+D)")
        act_bookmark.triggered.connect(self.bookmark_current_page)
        self.nav_bar.addAction(act_bookmark)

        # Pulsante Nuova Scheda
        act_new_tab = QAction("＋", self)
        act_new_tab.setToolTip("Nuova scheda (Ctrl+T)")
        act_new_tab.triggered.connect(lambda: self.add_new_tab(QUrl("https://www.google.com"), "Nuova scheda"))
        self.nav_bar.addAction(act_new_tab)

        # Pulsante Cronologia
        act_history = QAction("🕒", self)
        act_history.setToolTip("Cronologia (Ctrl+H)")
        act_history.triggered.connect(self.show_history_dialog)
        self.nav_bar.addAction(act_history)

        # Pulsante Stealth (Invisibilità a Veyon / Screenshot)
        self.btn_stealth = QPushButton("🛡️ Anti-Cattura: ON")
        self.btn_stealth.setCheckable(True)
        self.btn_stealth.setChecked(True)
        self.btn_stealth.setToolTip(
            "Quando è ON, la finestra e i suoi menu sono invisibili a Veyon, OBS, Teams e screenshot.\n"
            "Scorciatoia Boss-Key per nascondere/mostrare al volo la finestra: Ctrl+Spazio"
        )
        self.btn_stealth.clicked.connect(self.toggle_capture_protection)
        self.nav_bar.addWidget(self.btn_stealth)

        self.addToolBarBreak()

        # 2. Barra dei Preferiti (Bookmarks Bar)
        self.bookmarks_bar = QToolBar("Preferiti")
        self.bookmarks_bar.setMovable(False)
        self.addToolBar(self.bookmarks_bar)
        self.refresh_bookmarks_bar()

        # 3. Barra di Ricerca nella pagina (Ctrl+F) - nascosta di default
        self.find_bar = QToolBar("Trova nella pagina")
        self.find_bar.setMovable(False)
        self.find_input = QLineEdit()
        self.find_input.setPlaceholderText("Trova nella pagina...")
        self.find_input.setMaximumWidth(280)
        self.find_input.textChanged.connect(self.find_in_page)
        self.find_input.returnPressed.connect(self.find_in_page)
        self.find_bar.addWidget(QLabel("  🔍 "))
        self.find_bar.addWidget(self.find_input)
        btn_close_find = QAction("✕", self)
        btn_close_find.triggered.connect(self. close_find_bar)
        self.find_bar.addAction(btn_close_find)
        self.addToolBarBreak()
        self.addToolBar(self.find_bar)
        self.find_bar.hide()

        # 4. Area centrale con Schede (Tabs)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.on_tab_changed)
        self.setCentralWidget(self.tabs)

        # 5. Barra di stato e progresso caricamento / download
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumWidth(160)
        self.progress_bar.setMaximumHeight(12)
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
        QShortcut(QKeySequence("Escape"), self, activated=self.close_find_bar)
        QShortcut(QKeySequence("Ctrl++"), self, activated=lambda: self.zoom_page(0.1))
        QShortcut(QKeySequence("Ctrl+="), self, activated=lambda: self.zoom_page(0.1))
        QShortcut(QKeySequence("Ctrl+-"), self, activated=lambda: self.zoom_page(-0.1))
        QShortcut(QKeySequence("Ctrl+0"), self, activated=lambda: self.zoom_page(0.0, reset=True))

    # -------------------------------------------------------------------------
    # Protezione Anti-Cattura (SetWindowDisplayAffinity)
    # -------------------------------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        self.apply_protection()

    def apply_protection(self):
        hwnd = int(self.winId())
        ok = set_window_capture_protection(hwnd, self.capture_protected)
        if self.capture_protected and ok:
            self.btn_stealth.setText("🛡️ Anti-Cattura: ON")
            self.btn_stealth.setStyleSheet(
                "QPushButton { background-color: #1e7e34; color: white; font-weight: bold; padding: 4px 10px; border-radius: 4px; }"
            )
        else:
            self.btn_stealth.setText("👁️ Anti-Cattura: OFF")
            self.btn_stealth.setStyleSheet(
                "QPushButton { background-color: #c82333; color: white; font-weight: bold; padding: 4px 10px; border-radius: 4px; }"
            )

    def toggle_capture_protection(self):
        self.capture_protected = self.btn_stealth.isChecked()
        self.apply_protection()

    # -------------------------------------------------------------------------
    # Gestione Schede e Navigazione
    # -------------------------------------------------------------------------
    def add_new_tab(self, qurl: QUrl = None, label: str = "Nuova scheda") -> BrowserTab:
        browser = BrowserTab(self.profile, self)
        if qurl and not qurl.isEmpty():
            browser.setUrl(qurl)

        i = self.tabs.addTab(browser, label)
        self.tabs.setCurrentIndex(i)

        browser.urlChanged.connect(lambda q, b=browser: self.on_url_changed(q, b))
        browser.titleChanged.connect(lambda title, b=browser: self.on_title_changed(title, b))
        browser.loadStarted.connect(lambda: self.progress_bar.show())
        browser.loadProgress.connect(self.progress_bar.setValue)
        browser.loadFinished.connect(lambda _, b=browser: self.on_load_finished(b))
        browser.page().linkHovered.connect(lambda link: self.status.showMessage(link, 3000))

        return browser

    def current_browser(self) -> BrowserTab:
        return self.tabs.currentWidget()

    def close_tab(self, index: int):
        if self.tabs.count() <= 1:
            self.current_browser().setUrl(QUrl("https://www.google.com"))
            return
        widget = self.tabs.widget(index)
        self.tabs.removeTab(index)
        if widget:
            widget.deleteLater()

    def on_tab_changed(self, index: int):
        browser = self.current_browser()
        if browser:
            self.update_urlbar(browser.url(), browser)
            self.setWindowTitle(f"{browser.title() or 'Nuova scheda'} - Chrome")

    def on_title_changed(self, title: str, browser: BrowserTab):
        idx = self.tabs.indexOf(browser)
        if idx != -1:
            short_title = (title[:26] + "…") if len(title) > 26 else (title or "Scheda")
            self.tabs.setTabText(idx, short_title)
            self.tabs.setTabToolTip(idx, title)
        if browser == self.current_browser():
            self.setWindowTitle(f"{title or 'Nuova scheda'} - Chrome")

    def on_url_changed(self, q: QUrl, browser: BrowserTab):
        self.update_urlbar(q, browser)

    def on_load_finished(self, browser: BrowserTab):
        self.progress_bar.hide()
        url_str = browser.url().toString()
        title = browser.title() or url_str
        if url_str and not url_str.startswith("about:"):
            self.record_history(title, url_str)

    def navigate_to_url(self):
        text = self.url_bar.text().strip()
        if not text:
            return
        # Riconosce se è un URL diretto o una ricerca su Google
        if ("." in text or text.startswith("localhost")) and " " not in text:
            if not text.startswith(("http://", "https://", "file://")):
                text = "https://" + text
            q = QUrl(text)
        else:
            from urllib.parse import quote_plus
            q = QUrl(f"https://www.google.com/search?q={quote_plus(text)}")

        if self.current_browser():
            self.current_browser().setUrl(q)

    def update_urlbar(self, q: QUrl, browser: BrowserTab = None):
        if browser != self.current_browser():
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
    # Ricerca nella pagina (Ctrl+F) e Fullscreen video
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

    def exit_html_fullscreen(self):
        self.nav_bar.show()
        self.bookmarks_bar.show()
        self.tabs.tabBar().show()
        self.status.show()
        if self._was_maximized:
            self.showMaximized()
        else:
            self.showNormal()

    # -------------------------------------------------------------------------
    # Preferiti (Bookmarks) e Cronologia (History)
    # -------------------------------------------------------------------------
    def refresh_bookmarks_bar(self):
        self.bookmarks_bar.clear()
        for idx, bm in enumerate(self.bookmarks):
            btn = QPushButton(bm["title"])
            btn.setToolTip(bm["url"])
            btn.setFlat(True)
            btn.setStyleSheet(
                "QPushButton { color: #e8eaed; padding: 3px 8px; border-radius: 4px; font-size: 12px; }"
                "QPushButton:hover { background-color: #3c4043; }"
            )
            url_str = bm["url"]
            btn.clicked.connect(lambda _, u=url_str: self.current_browser().setUrl(QUrl(u)))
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
            self, "Aggiungi ai Preferiti", "Nome del preferito:", text=default_title
        )
        if ok and title.strip():
            self.bookmarks.append({"title": title.strip(), "url": url})
            self.save_json(BOOKMARKS_FILE, self.bookmarks)
            self.refresh_bookmarks_bar()

    def bookmark_context_menu(self, global_pos, index: int):
        menu = QMenu(self)
        act_open_new = menu.addAction("Apri in una nuova scheda")
        act_delete = menu.addAction("Rimuovi dai preferiti")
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
        dlg.setWindowTitle("Cronologia di navigazione")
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
        btn_clear = QPushButton("Cancella tutta la cronologia")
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
    # Gestione Download File
    # -------------------------------------------------------------------------
    def on_download_requested(self, download: QWebEngineDownloadRequest):
        default_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        default_path = os.path.join(default_dir, download.downloadFileName())
        save_path, _ = QFileDialog.getSaveFileName(self, "Salva file", default_path)
        if not save_path:
            download.cancel()
            return

        download.setDownloadDirectory(os.path.dirname(save_path))
        download.setDownloadFileName(os.path.basename(save_path))
        download.accept()

        self.status.showMessage(f"Download in corso: {os.path.basename(save_path)}...")
        download.isFinishedChanged.connect(
            lambda: self.status.showMessage(f"Download completato: {save_path}", 6000)
        )

    # -------------------------------------------------------------------------
    # Utilità JSON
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
    app = QApplication(sys.argv)
    window = StealthBrowser()

    # Filtro globale che protegge anche menu tasto destro, tendine e finestre secondarie
    protection_filter = WindowProtectionFilter(window)
    app.installEventFilter(protection_filter)

    window.show()
    sys.exit(app.exec())
