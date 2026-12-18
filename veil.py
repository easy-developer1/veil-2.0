"""Veil: a small browser with a Tor mode and a clearly marked direct mode."""
import atexit
import hashlib
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import threading
import urllib.request
from pathlib import Path
from urllib.parse import quote_plus

from PyQt6.QtCore import QObject, QPointF, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QIcon, QPolygonF, QRadialGradient, QKeySequence, QPainter, QPen, QShortcut
from PyQt6.QtNetwork import QNetworkProxy
from ui import (ENGINES, Settings, SettingsDialog, SidePanel, Toast, build_style, error_html,
                home_html as page_html)
from PyQt6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineSettings,
                                   QWebEngineUrlRequestInterceptor)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
                             QProgressBar, QPushButton, QSpinBox, QStackedWidget, QTabWidget, QVBoxLayout, QWidget)

SEARCH = "https://duckduckgogg42xjoc72x3sjasowoarfbgcmvfimaftt6twagswzczad.onion/?q="
CLEAR_SEARCH = "https://duckduckgo.com/?q="
HOME = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Veil"
TOR_PORT = 9250  # Veil's own Tor, so it never clashes with Tor Browser
TRACKERS = ("doubleclick.net", "google-analytics.com", "googletagmanager.com",
            "googlesyndication.com", "connect.facebook.net", "hotjar.com",
            "scorecardresearch.com", "adservice.google.com")

STYLE = """
QMainWindow, QWidget { background:#1b1230; color:#efe9ff; font-family:'Segoe UI'; font-size:13px; }
QLineEdit { background:#2a1d49; border:2px solid #3d2b68; border-radius:18px; padding:8px 16px;
            selection-background-color:#8b5cf6; }
QLineEdit:focus { border-color:#a78bfa; }
QPushButton { background:#2a1d49; border:0; border-radius:10px; padding:8px 13px; }
QPushButton:hover { background:#46307a; }
QPushButton:checked { background:#8b5cf6; }
QTabBar::tab { background:#22173d; padding:8px 18px; margin-right:3px;
               border-top-left-radius:10px; border-top-right-radius:10px; max-width:200px; }
QTabBar::tab:selected { background:#46307a; }
QTabWidget::pane { border:0; }
QProgressBar { background:transparent; border:0; max-height:3px; }
QProgressBar::chunk { background:#5eead4; }
QPushButton#primary { background:#8b5cf6; font-size:16px; font-weight:600; padding:13px 30px; }
QPushButton#primary:hover { background:#a78bfa; }
QSpinBox { background:#2a1d49; border:0; border-radius:8px; padding:7px; }
QLabel#title { font-size:54px; font-weight:700; }
"""


def home_html(message):
    return f"""<html><body style="background:#1b1230;color:#efe9ff;font-family:Segoe UI,sans-serif;
    text-align:center;padding-top:14vh">
    <div style="width:110px;height:110px;margin:auto;border-radius:50%;
    background:repeating-radial-gradient(#8b5cf6 0 7px,#1b1230 7px 14px)"></div>
    <h1 style="font-size:52px;margin:18px">Veil</h1><p style="color:#b9a9e6">{message}</p></body></html>"""


def port_open(host, port):
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


def fetch(url):
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


def find_tor_exe():
    local = HOME / "tor-bundle" / "tor" / "tor.exe"
    if local.exists():
        return str(local)
    return shutil.which("tor")


def download_tor(say):
    """Fetch the official Tor Expert Bundle and check its published SHA-256."""
    say("Downloading Tor from torproject.org (first run only)…", 2)
    info = json.loads(fetch("https://aus1.torproject.org/torbrowser/update_3/release/downloads.json"))
    version = info["version"]
    base = f"https://archive.torproject.org/tor-package-archive/torbrowser/{version}/"
    name = f"tor-expert-bundle-windows-x86_64-{version}.tar.gz"
    data = fetch(base + name)
    sums = fetch(base + "sha256sums-signed-build.txt").decode()
    if f"{hashlib.sha256(data).hexdigest()}  {name}" not in sums:
        raise RuntimeError("Tor download failed its checksum")
    HOME.mkdir(parents=True, exist_ok=True)
    archive = HOME / name
    archive.write_bytes(data)
    with tarfile.open(archive) as tar:
        tar.extractall(HOME / "tor-bundle", filter="data")
    archive.unlink()


class Connector(QObject):
    progress = pyqtSignal(str, int)
    ready = pyqtSignal(int)
    failed = pyqtSignal(str)
    process = None
    busy = False

    def auto(self):
        if not self.busy:
            self.busy = True
            threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        try:
            for port in (9150, 9050):  # an already running Tor
                if port_open("127.0.0.1", port):
                    return self.ready.emit(port)
            if not find_tor_exe():
                if os.name != "nt":
                    raise RuntimeError("Install tor with your package manager, then retry")
                download_tor(self.progress.emit)
            self.stop()
            (HOME / "tor-data").mkdir(parents=True, exist_ok=True)
            self.process = subprocess.Popen(
                [find_tor_exe(), "--SocksPort", str(TOR_PORT),
                 "--DataDirectory", str(HOME / "tor-data")],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            watchdog = threading.Timer(120, self.process.kill)
            watchdog.start()
            for line in self.process.stdout:
                match = re.search(r"Bootstrapped (\d+)%", line)
                if match:
                    percent = int(match.group(1))
                    self.progress.emit("Building your Tor circuit…", percent)
                    if percent == 100:
                        watchdog.cancel()
                        self.ready.emit(TOR_PORT)
                        # keep draining so Tor never stalls on a full pipe
                        for _ in self.process.stdout:
                            pass
                        return
            watchdog.cancel()
            raise RuntimeError("Tor could not connect. Your network may block Tor")
        except Exception as error:
            self.failed.emit(str(error))
        finally:
            self.busy = False

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.kill()


SHIELD = [(.5, .12), (.82, .24), (.82, .5), (.5, .88), (.18, .5), (.18, .24)]


def resource(name):
    return str(Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / name)


class Rings(QWidget):
    """Veil shield logo with a soft pulsing glow."""
    def __init__(self):
        super().__init__()
        self.phase = 0.0
        self.setMinimumHeight(220)
        timer = QTimer(self)
        timer.timeout.connect(self.tick)
        timer.start(50)

    def tick(self):
        if self.isVisible():
            self.phase += 0.07
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = min(self.height(), 220)
        cx, cy = self.width() / 2, self.height() / 2
        glow = QRadialGradient(QPointF(cx, cy), size * 0.75)
        edge = QColor("#00D9FF")
        edge.setAlpha(int(70 + 35 * math.sin(self.phase)))
        glow.setColorAt(0, edge)
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(QPointF(cx, cy), size * 0.75, size * 0.75)

        def pt(x, y):
            return QPointF(cx + (x - .5) * size, cy + (y - .5) * size)
        outline = QPolygonF([pt(x, y) for x, y in SHIELD])
        p.setBrush(QColor("#101827"))
        p.setPen(QPen(QColor("#00D9FF"), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.drawPolygon(outline)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#00D9FF"), 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline(QPolygonF([pt(.36, .38), pt(.5, .62), pt(.64, .38)]))


class ConnectScreen(QWidget):
    def __init__(self, on_auto, on_manual, on_direct):
        super().__init__()

        def row(*widgets):
            box = QHBoxLayout()
            box.addStretch()
            for w in widgets:
                box.addWidget(w)
            box.addStretch()
            return box

        def button(text, action):
            b = QPushButton(text)
            b.clicked.connect(action)
            return b

        title = QLabel("Veil", objectName="title")
        self.note = QLabel("Choose how to connect")
        self.note.setWordWrap(True)
        self.note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bar = QProgressBar(textVisible=False)
        self.bar.setFixedWidth(420)
        auto = button("Auto connect", on_auto)
        auto.setObjectName("primary")
        self.host = QLineEdit("127.0.0.1")
        self.host.setFixedWidth(160)
        self.port = QSpinBox(maximum=65535, value=9150)
        manual = button("Manual connect", lambda: on_manual(self.host.text().strip(), self.port.value()))

        layout = QVBoxLayout(self)
        layout.addStretch()
        layout.addWidget(Rings())
        layout.addLayout(row(title))
        layout.addWidget(self.note)
        layout.addLayout(row(self.bar))
        layout.addLayout(row(auto))
        layout.addLayout(row(QLabel("Tor SOCKS proxy"), self.host, self.port, manual))
        layout.addLayout(row(button("Browse without Tor (not private)", on_direct)))
        layout.addStretch()

    def show_state(self, text, percent=0):
        self.note.setText(text)
        self.bar.setValue(percent)


class Guard(QWebEngineUrlRequestInterceptor):
    """Blocks everything until a mode is chosen, then filters trackers and upgrades HTTP."""
    mode = None  # None, "tor" or "direct"
    cfg = {}
    blocked = 0

    def interceptRequest(self, info):
        url = info.requestUrl()
        host = url.host().lower()
        if url.scheme() in ("data", "blob", "about"):
            return
        if self.mode is None and host != "check.torproject.org":
            info.block(True)
        elif self.cfg.get("trackers") and any(host == t or host.endswith("." + t) for t in TRACKERS):
            self.blocked += 1
            info.block(True)
        elif self.cfg.get("https") and url.scheme() == "http" and not host.endswith(".onion"):
            url.setScheme("https")
            info.redirect(url)


class Page(QWebEnginePage):
    def __init__(self, profile, window):
        super().__init__(profile, window)
        self.window_ref = window
        self.settings().setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
        self.fullScreenRequested.connect(self.on_fullscreen)

    def on_fullscreen(self, request):
        request.accept()
        self.window_ref.set_fullscreen(request.toggleOn())

    def createWindow(self, _type):
        return self.window_ref.new_tab().page()


class Veil(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Veil")
        self.resize(1200, 780)
        self.cfg = Settings()
        self.guard = Guard()
        self.guard.cfg = self.cfg.d
        self.visited = []
        self.js_on = True

        def button(text, tip, action):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(action)
            return b

        self.address = QLineEdit(placeholderText="Search DuckDuckGo or enter an address")
        self.address.returnPressed.connect(self.navigate)
        self.status = QLabel("Connecting to Tor…")
        self.safe = button("Safest mode", "Turn JavaScript off", self.toggle_js)
        self.safe.setCheckable(True)

        bar = QHBoxLayout()
        for w in (button("◀", "Back", lambda: self.view().back()),
                  button("▶", "Forward", lambda: self.view().forward()),
                  button("⟳", "Reload", lambda: self.view().reload())):
            bar.addWidget(w)
        bar.addWidget(self.address, 1)
        bar.addWidget(self.safe)
        bar.addWidget(button("Wipe session", "Close tabs, erase cookies and cache", self.wipe))
        bar.addWidget(button("+", "New tab", lambda: self.new_tab()))

        self.progress = QProgressBar(textVisible=False)
        self.tabs = QTabWidget(tabsClosable=True, documentMode=True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.sync)

        layout = QVBoxLayout()
        layout.addLayout(bar)
        layout.addWidget(self.progress)
        body = QHBoxLayout()
        body.addWidget(self.tabs, 1)
        self.side = SidePanel(self)
        body.addWidget(self.side)
        layout.addLayout(body, 1)
        layout.addWidget(self.status)
        root = QWidget()
        root.setLayout(layout)
        self.star = button("☆", "Bookmark this page", self.bookmark)
        for w in (button("⌂", "Home", self.go_home), self.star,
                  button("⬇", "Downloads", lambda: self.side.show_page(1)),
                  button("🛡", "Privacy panel", lambda: self.side.show_page(0)),
                  button("⚙", "Settings", lambda: SettingsDialog(self).exec())):
            bar.addWidget(w)
        self.toast = Toast(self)
        self.connector = Connector()
        self.connector.progress.connect(lambda t, p: self.screen.show_state(t, p))
        self.connector.ready.connect(lambda port: self.use_tor("127.0.0.1", port))
        self.connector.failed.connect(lambda e: self.screen.show_state(f"Could not connect: {e}"))
        atexit.register(self.connector.stop)
        self.screen = ConnectScreen(self.auto_connect, self.use_tor, self.use_direct)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.screen)
        self.stack.addWidget(root)
        self.setCentralWidget(self.stack)
        bar.addWidget(button("Connection", "Back to the connect screen", self.disconnect_all))

        for keys, action in (("Ctrl+T", self.new_tab),
                             ("Ctrl+W", lambda: self.close_tab(self.tabs.currentIndex())),
                             ("F11", self.toggle_fullscreen),
                             ("Esc", lambda: self.set_fullscreen(False)),
                             ("Ctrl+L", lambda: (self.address.setFocus(), self.address.selectAll()))):
            QShortcut(QKeySequence(keys), self, activated=action)

        self.checker = None
        self.make_profile()

    # ----- privacy -----
    def make_profile(self):
        self.profile = QWebEngineProfile(self)
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)  # no name = off the record (memory only)
        self.profile.setUrlRequestInterceptor(self.guard)
        agent = re.sub(r"QtWebEngine/\S+ ", "", self.profile.httpUserAgent())
        self.profile.setHttpUserAgent(agent)
        self.profile.downloadRequested.connect(self.side.add_download)
        self.profile.cookieStore().setCookieFilter(
            lambda r: not (self.cfg.d["block3p"] and r.thirdParty))
        self.profile.setHttpAcceptLanguage("en-US,en;q=0.5")
        s = self.profile.settings()
        A = QWebEngineSettings.WebAttribute
        s.setAttribute(A.WebRTCPublicInterfacesOnly, True)
        s.setAttribute(A.DnsPrefetchEnabled, False)
        s.setAttribute(A.PluginsEnabled, False)
        s.setAttribute(A.WebGLEnabled, False)
        s.setAttribute(A.JavascriptEnabled, self.js_on)

    # ----- connecting -----
    def auto_connect(self):
        self.screen.show_state("Looking for Tor…", 1)
        self.connector.auto()

    def use_tor(self, host, port):
        if not port_open(host, port):
            self.screen.show_state(f"Nothing is listening on {host}:{port}. Try Auto connect.")
            return
        self.reset()
        QNetworkProxy.setApplicationProxy(
            QNetworkProxy(QNetworkProxy.ProxyType.Socks5Proxy, host, port))
        self.screen.show_state("Checking that traffic goes through Tor…", 95)
        self.checker = QWebEnginePage(self.profile, self)
        page = self.checker
        page.loadFinished.connect(lambda ok: page.toPlainText(self.on_check))
        page.load(QUrl("https://check.torproject.org/api/ip"))

    def on_check(self, text):
        try:
            data = json.loads(text)
        except ValueError:
            data = {}
        if data.get("IsTor"):
            self.enter("tor", f"🟢 Tor connected. Exit IP: {data.get('IP')}")
        else:
            self.screen.show_state("That connection is not going through Tor. Try Auto connect.")

    def use_direct(self):
        self.reset()
        QNetworkProxy.setApplicationProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self.enter("direct", "🟠 Direct connection. Tor is OFF: sites see your real IP.")

    def enter(self, mode, message):
        self.guard.mode = mode
        self.status.setText(message)
        self.harden(mode == "tor")
        self.new_tab()
        self.stack.setCurrentIndex(1)

    def harden(self, tor):
        """Tor mode starts with JavaScript and canvas reading off, in a common window size."""
        self.js_on = not (tor and self.cfg.d["js_off_tor"])
        self.safe.setChecked(not self.js_on)
        A = QWebEngineSettings.WebAttribute
        self.profile.settings().setAttribute(A.JavascriptEnabled, self.js_on)
        self.profile.settings().setAttribute(A.ReadingFromCanvasEnabled, not tor)

    def disconnect_all(self):
        self.reset()
        self.screen.show_state("Choose how to connect")
        self.stack.setCurrentIndex(0)

    def reset(self):
        """Close every tab and start a fresh memory-only profile."""
        self.guard.mode = None
        if self.checker:
            self.checker.deleteLater()
            self.checker = None
        while self.tabs.count():
            view = self.tabs.widget(0)
            self.tabs.removeTab(0)
            view.page().deleteLater()
            view.deleteLater()
        old = self.profile
        self.make_profile()
        QTimer.singleShot(1000, old.deleteLater)

    def toggle_js(self):
        self.js_on = not self.safe.isChecked()
        self.profile.settings().setAttribute(
            QWebEngineSettings.WebAttribute.JavascriptEnabled, self.js_on)
        for i in range(self.tabs.count()):
            view = self.tabs.widget(i)
            view.settings().setAttribute(
                QWebEngineSettings.WebAttribute.JavascriptEnabled, self.js_on)
            view.reload()

    def wipe(self):
        mode = self.guard.mode
        self.reset()
        self.guard.mode = mode
        self.harden(mode == "tor")
        self.new_tab()

    # ----- pages and settings -----
    def search_url(self):
        engine = self.cfg.d["engine"]
        if self.guard.mode == "tor" and engine == "DuckDuckGo":
            return SEARCH
        return ENGINES[engine]

    def home_page(self, view):
        tor = self.guard.mode == "tor"
        view.setHtml(page_html(self.cfg.d, "Tor mode" if tor else "Direct mode (Tor off)",
                               self.status.text().lstrip("🟢🟠 "), self.search_url(), self.visited))

    def go_home(self):
        home = self.cfg.d["homepage"]
        if home:
            self.view().load(QUrl(home if "://" in home else "https://" + home))
        else:
            self.home_page(self.view())

    def bookmark(self):
        url = self.view().url().toString()
        books = self.cfg.d["bookmarks"]
        if not url.startswith(("http://", "https://")):
            return self.toast.say("Open a website first")
        books.remove(url) if url in books else books.append(url)
        self.cfg.save()
        self.toast.say("Bookmark added" if url in books else "Bookmark removed")
        self.sync()

    def loaded(self, view, ok):
        url = view.url().toString()
        if view.property("err"):
            return view.setProperty("err", False)
        if not ok and url.startswith(("http://", "https://")):
            view.setProperty("err", True)
            view.setHtml(error_html(url, self.guard.mode == "tor", self.cfg.d["accent"]), view.url())
        elif ok and self.cfg.d["history"] and url.startswith(("http://", "https://")):
            self.visited = [(view.title(), url)] + [v for v in self.visited if v[1] != url][:7]

    def apply_settings(self):
        QApplication.instance().setStyleSheet(build_style(self.cfg.d))
        self.cfg.save()
        if self.guard.mode:
            self.harden(self.guard.mode == "tor")
        self.side.refresh()

    def set_fullscreen(self, on):
        self.showFullScreen() if on else self.showNormal()

    def toggle_fullscreen(self):
        self.set_fullscreen(not self.isFullScreen())

    # ----- tabs -----
    def view(self):
        return self.tabs.currentWidget()

    def new_tab(self):
        view = QWebEngineView()
        view.setPage(Page(self.profile, self))
        view.titleChanged.connect(
            lambda t, v=view: self.tabs.setTabText(self.tabs.indexOf(v), t[:24] or "New tab"))
        view.urlChanged.connect(lambda _u: self.sync())
        view.loadProgress.connect(lambda p: self.progress.setValue(0 if p == 100 else p))
        self.tabs.setCurrentIndex(self.tabs.addTab(view, "New tab"))
        view.loadFinished.connect(lambda ok, v=view: self.loaded(v, ok))
        self.home_page(view)
        return view

    def close_tab(self, index):
        if self.tabs.count() == 1:
            self.new_tab()
        view = self.tabs.widget(index)
        self.tabs.removeTab(index)
        view.page().deleteLater()
        view.deleteLater()

    def sync(self, *_):
        if self.view():
            url = self.view().url().toString()
            self.address.setText("" if url.startswith(("data:", "about:")) else url)
            self.star.setText("★" if url in self.cfg.d["bookmarks"] else "☆")

    def navigate(self):
        text = self.address.text().strip()
        if not text:
            return
        if "://" in text:
            url = text
        elif "." in text and " " not in text:
            host = text.split("/")[0]
            url = ("http://" if host.endswith(".onion") else "https://") + text
        else:
            url = self.search_url() + quote_plus(text)
        if QUrl(url).scheme() in ("http", "https"):
            self.view().load(QUrl(url))


def main():
    flags = ["--force-webrtc-ip-handling-policy=disable_non_proxied_udp", "--disable-quic"]
    app = QApplication(sys.argv[:1] + flags)
    app.setStyleSheet(build_style(Settings().d))
    app.setWindowIcon(QIcon(resource("assets/veil.png")))
    window = Veil()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
