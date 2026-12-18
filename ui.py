"""Veil UI: theme, new-tab page, side panels, settings, toasts. No telemetry; settings stay local."""
import json
import os
import platform
from html import escape
from pathlib import Path

from PyQt6.QtCore import (PYQT_VERSION_STR, QT_VERSION_STR, QEasingCurve, QPropertyAnimation,
                          Qt, QTimer, QUrl)
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWebEngineCore import QWebEngineDownloadRequest as DL
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFrame,
                             QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                             QProgressBar, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout,
                             QWidget)

HOME = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Veil"
VERSION = "2.0"
ENGINES = {"DuckDuckGo": "https://duckduckgo.com/?q=",
           "Startpage": "https://www.startpage.com/do/search?q=",
           "Brave Search": "https://search.brave.com/search?q="}
ACCENTS = {"Cyan": "#00D9FF", "Blue": "#397BFF", "Violet": "#9B7BFF", "Green": "#3DDC97"}
SITES = (("DuckDuckGo", "https://duckduckgo.com/"), ("Wikipedia", "https://www.wikipedia.org/"),
         ("Tor Project", "https://www.torproject.org/"), ("EFF", "https://www.eff.org/"))
DEFAULTS = dict(accent="#00D9FF", compact=False, anim=True, homepage="", engine="DuckDuckGo",
                trackers=True, https=True, block3p=True, js_off_tor=True, history=False,
                notify=True, downloads=str(Path.home() / "Downloads"), bookmarks=[])


class Settings:
    path = HOME / "settings.json"

    def __init__(self):
        self.d = dict(DEFAULTS)
        try:
            self.d.update(json.loads(self.path.read_text()))
        except (OSError, ValueError):
            pass

    def save(self):
        try:
            HOME.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.d))
        except OSError:
            pass


def build_style(c):
    a, pad = c["accent"], ("5px 10px" if c["compact"] else "9px 14px")
    return f"""
QMainWindow, QWidget {{ background:#080D16; color:#EAF4FF; font-family:'Segoe UI'; font-size:13px; }}
QFrame#panel, QDialog, QListWidget {{ background:#101827; }}
QLineEdit, QComboBox, QSpinBox {{ background:#141F30; border:1px solid #1f2d44; border-radius:16px;
    padding:{pad}; selection-background-color:{a}; }}
QLineEdit:focus, QComboBox:focus {{ border-color:{a}; }}
QPushButton {{ background:#141F30; border:1px solid transparent; border-radius:10px; padding:{pad}; }}
QPushButton:hover {{ border-color:{a}; }}
QPushButton:checked {{ background:{a}; color:#080D16; }}
QPushButton:disabled {{ color:#8293A8; }}
QPushButton#primary {{ background:{a}; color:#080D16; font-size:16px; font-weight:600; padding:13px 30px; }}
QLabel#title {{ font-size:54px; font-weight:700; color:{a}; }}
QLabel#muted {{ color:#8293A8; }}
QTabBar::tab {{ background:#101827; padding:{pad}; margin-right:3px; max-width:200px;
    border-top-left-radius:10px; border-top-right-radius:10px; }}
QTabBar::tab:selected {{ background:#141F30; border-bottom:2px solid {a}; }}
QTabWidget::pane {{ border:0; }}
QProgressBar {{ background:#141F30; border:0; border-radius:2px; max-height:4px; }}
QProgressBar::chunk {{ background:{a}; border-radius:2px; }}
QListWidget::item {{ padding:10px; border-radius:8px; }}
QListWidget::item:selected {{ background:#141F30; color:{a}; }}
QCheckBox::indicator:checked {{ background:{a}; border-radius:4px; }}
QScrollArea {{ border:0; }}
"""


def home_html(c, mode, status, search_url, visited):
    action = escape(search_url.split("?")[0])
    links = list(SITES) + [(u.split("//")[-1][:22], u) for u in c["bookmarks"]]
    cards = "".join(f'<a href="{escape(u)}">{escape(n)}</a>' for n, u in links)
    recent = "".join(f'<a href="{escape(u)}">{escape(t[:22] or u[:22])}</a>' for t, u in visited)
    recent = f"<h3>This session</h3><div class=g>{recent}</div>" if recent and c["history"] else ""
    dots = "".join(f'<i style="left:{(k * 37) % 100}%;animation-delay:-{k * 1.7}s"></i>' for k in range(14)) \
        if c["anim"] else ""
    return f"""<html><head><style>
body{{margin:0;background:radial-gradient(circle at 50% 0,#101c33,#080D16 70%);color:#EAF4FF;
font-family:Segoe UI,sans-serif;text-align:center;overflow:hidden}}
i{{position:absolute;bottom:-10px;width:4px;height:4px;border-radius:50%;background:{c['accent']};
opacity:.35;animation:up 18s linear infinite}}@keyframes up{{to{{transform:translateY(-110vh)}}}}
main{{position:relative;padding-top:11vh}}h1{{font-size:64px;margin:0;letter-spacing:10px;color:{c['accent']}}}
p{{color:#8293A8}}form{{margin:26px auto;width:min(560px,80%)}}
input{{width:100%;box-sizing:border-box;padding:15px 22px;border-radius:30px;border:1px solid #1f2d44;
background:rgba(20,31,48,.8);color:#EAF4FF;font-size:16px;outline:0}}input:focus{{border-color:{c['accent']}}}
.g{{display:flex;gap:12px;justify-content:center;flex-wrap:wrap}}
a{{padding:12px 20px;border-radius:12px;background:rgba(20,31,48,.8);color:#EAF4FF;text-decoration:none;
border:1px solid #1f2d44}}a:hover{{border-color:{c['accent']}}}h3{{color:#8293A8;font-weight:400}}
.s{{display:inline-block;margin:6px;padding:6px 14px;border-radius:20px;background:#141F30;font-size:13px}}
</style></head><body>{dots}<main><h1>VEIL</h1><p>Welcome back. Search without leaving a trail.</p>
<form action="{action}" method="get"><input name="q" placeholder="Search with {escape(c['engine'])}" autofocus></form>
<div class=g>{cards}</div>{recent}<p><span class=s>{escape(mode)}</span>
<span class=s>{escape(status)}</span></p></main></body></html>"""


def error_html(url, tor, accent):
    hint = ("Some sites block Tor exits, and .onion sites can be offline. Try again, or turn JavaScript on."
            if tor else "Check your internet connection and the address.")
    return f"""<html><body style="background:#080D16;color:#EAF4FF;font-family:Segoe UI;text-align:center;padding-top:16vh">
<h1 style="color:{accent}">This page can't be reached</h1><p style="color:#8293A8">{escape(url)}</p>
<p>{hint}</p><a href="{escape(url)}" style="color:{accent}">Try again</a></body></html>"""


class Toast(QLabel):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setStyleSheet("background:#141F30;border:1px solid #00D9FF;border-radius:12px;padding:10px 18px;")
        self.fx = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.fx)
        self.fade = QPropertyAnimation(self.fx, b"opacity", self)
        self.timer = QTimer(self, singleShot=True, timeout=lambda: self.go(0))
        self.hide()

    def go(self, end):
        self.fade.stop()
        self.fade.setDuration(200 if self.win.cfg.d["anim"] else 0)
        self.fade.setEndValue(end)
        self.fade.start()

    def say(self, text):
        self.setText(text)
        self.adjustSize()
        self.move((self.win.width() - self.width()) // 2, self.win.height() - 90)
        self.show()
        self.raise_()
        self.fx.setOpacity(0)
        self.go(1)
        self.timer.start(2400)


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


class Row(QFrame):
    def __init__(self, item, win):
        super().__init__()
        self.item, self.win = item, win
        self.name = QLabel(item.downloadFileName())
        self.info = QLabel("Starting…", objectName="muted")
        self.bar = QProgressBar(textVisible=False)
        cancel = QPushButton("Cancel", clicked=item.cancel)
        folder = QPushButton("Open folder", clicked=lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(item.downloadDirectory())))
        lay = QVBoxLayout(self)
        buttons = QHBoxLayout()
        buttons.addWidget(cancel)
        buttons.addWidget(folder)
        for w in (self.name, self.bar, self.info):
            lay.addWidget(w)
        lay.addLayout(buttons)
        item.receivedBytesChanged.connect(self.update_state)
        item.stateChanged.connect(self.update_state)

    def update_state(self, *_):
        i, total = self.item, self.item.totalBytes()
        if total > 0:
            self.bar.setValue(int(i.receivedBytes() * 100 / total))
        words = {DL.DownloadState.DownloadInProgress: "Downloading", DL.DownloadState.DownloadCompleted: "Completed",
                 DL.DownloadState.DownloadCancelled: "Cancelled", DL.DownloadState.DownloadInterrupted: "Failed"}
        self.info.setText(f"{words.get(i.state(), '')}  {human(i.receivedBytes())}"
                          + (f" of {human(total)}" if total > 0 else ""))
        if i.state() == DL.DownloadState.DownloadCompleted and self.win.cfg.d["notify"]:
            self.win.toast.say(f"Downloaded {i.downloadFileName()}")


class SidePanel(QFrame):
    """Slide-out panel: page 0 privacy status, page 1 downloads."""
    def __init__(self, win):
        super().__init__(objectName="panel")
        self.win = win
        self.setMaximumWidth(0)
        self.setMinimumWidth(0)
        self.privacy = QLabel(wordWrap=True, textFormat=Qt.TextFormat.RichText,
                              alignment=Qt.AlignmentFlag.AlignTop)
        self.list = QVBoxLayout()
        self.list.addStretch()
        holder = QWidget()
        holder.setLayout(self.list)
        scroll = QScrollArea(widgetResizable=True)
        scroll.setWidget(holder)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.privacy)
        self.pages.addWidget(scroll)
        QVBoxLayout(self).addWidget(self.pages)
        self.anim = QPropertyAnimation(self, b"maximumWidth", self)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def show_page(self, index):
        closing = self.maximumWidth() > 0 and self.pages.currentIndex() == index
        self.pages.setCurrentIndex(index)
        self.refresh()
        self.anim.stop()
        self.anim.setDuration(180 if self.win.cfg.d["anim"] else 0)
        self.anim.setEndValue(0 if closing else 330)
        self.anim.start()

    def add_download(self, item):
        item.setDownloadDirectory(self.win.cfg.d["downloads"])
        item.accept()
        self.list.insertWidget(0, Row(item, self.win))
        self.win.toast.say(f"Downloading {item.downloadFileName()}")

    def refresh(self):
        w, c = self.win, self.win.cfg.d
        tor = w.guard.mode == "tor"
        P, L, N = ("<b style='color:#3DDC97'>Protected</b>", "<b style='color:#FFB020'>Limited protection</b>",
                   "<b style='color:#FF6B6B'>Not protected</b>")
        rows = [("Tracker blocking", L + f"<br>Small built-in list, {w.guard.blocked} blocked" if c["trackers"] else N),
                ("HTTPS upgrade", P if c["https"] else N),
                ("JavaScript", P + " (off)" if not w.js_on else L + " (on)"),
                ("Cookies", (P if c["block3p"] else L) + "<br>Memory only, 3rd-party " + ("blocked" if c["block3p"] else "allowed")),
                ("WebRTC", P if tor else L),
                ("Fingerprinting", L + "<br>Canvas reading off in Tor mode; sites can still identify Veil"),
                ("Connection", P + " via Tor" if tor else N + " (direct)")]
        body = "".join(f"<p><span style='color:#8293A8'>{k}</span><br>{v}</p>" for k, v in rows)
        self.privacy.setText(f"<h2>Privacy</h2>{body}<p style='color:#8293A8'>Profile: off the record. "
                             f"Tabs: {w.tabs.count()}. Nothing is saved to disk.</p>")


class SettingsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win, self.c = win, win.cfg.d
        self.setWindowTitle("Settings")
        self.resize(720, 460)
        names = ("General", "Privacy", "Appearance", "Downloads", "About")
        nav = QListWidget()
        nav.addItems(names)
        self.pages = QStackedWidget()
        nav.currentRowChanged.connect(self.pages.setCurrentIndex)
        nav.setFixedWidth(170)
        for build in (self.general, self.privacy, self.appearance, self.downloads, self.about):
            page = QWidget()
            lay = QVBoxLayout(page)
            build(lay)
            lay.addStretch()
            self.pages.addWidget(page)
        root = QHBoxLayout(self)
        root.addWidget(nav)
        root.addWidget(self.pages, 1)
        nav.setCurrentRow(0)

    def set(self, key, value):
        self.c[key] = value
        self.win.apply_settings()

    def check(self, lay, key, text):
        box = QCheckBox(text)
        box.setChecked(self.c[key])
        box.toggled.connect(lambda v: self.set(key, v))
        lay.addWidget(box)

    def general(self, lay):
        home = QLineEdit(self.c["homepage"], placeholderText="Blank = Veil start page")
        home.editingFinished.connect(lambda: self.set("homepage", home.text().strip()))
        engine = QComboBox()
        engine.addItems(ENGINES)
        engine.setCurrentText(self.c["engine"])
        engine.currentTextChanged.connect(lambda t: self.set("engine", t))
        default = QPushButton("Make Veil the default browser (unavailable)")
        default.setEnabled(False)
        for w in (QLabel("Homepage"), home, QLabel("Search engine (DuckDuckGo uses its onion address in Tor mode)"),
                  engine, QLabel("Startup: Veil always opens a clean session; nothing is restored."), default):
            lay.addWidget(w)

    def privacy(self, lay):
        for key, text in (("trackers", "Block known trackers (small built-in list)"),
                          ("block3p", "Block third-party cookies"),
                          ("https", "Upgrade http:// to https:// (not .onion)"),
                          ("js_off_tor", "Start with JavaScript off in Tor mode"),
                          ("history", "Show this session's visited sites on the start page (memory only)")):
            self.check(lay, key, text)
        lay.addWidget(QLabel("WebRTC: public-interface-only, plus non-proxied UDP disabled. Not adjustable."))
        lay.addWidget(QPushButton("Wipe session now", clicked=self.win.wipe))

    def appearance(self, lay):
        theme = QCheckBox("Dark theme (the only theme)")
        theme.setChecked(True)
        theme.setEnabled(False)
        accent = QComboBox()
        accent.addItems(ACCENTS)
        accent.setCurrentText(next((n for n, h in ACCENTS.items() if h == self.c["accent"]), "Cyan"))
        accent.currentTextChanged.connect(lambda n: self.set("accent", ACCENTS[n]))
        lay.addWidget(theme)
        lay.addWidget(QLabel("Accent colour"))
        lay.addWidget(accent)
        self.check(lay, "compact", "Compact layout")
        self.check(lay, "anim", "Animations")

    def downloads(self, lay):
        where = QLabel(self.c["downloads"])

        def pick():
            folder = QFileDialog.getExistingDirectory(self, "Download folder", self.c["downloads"])
            if folder:
                where.setText(folder)
                self.set("downloads", folder)
        lay.addWidget(QLabel("Download folder"))
        lay.addWidget(where)
        lay.addWidget(QPushButton("Change…", clicked=pick))
        self.check(lay, "notify", "Show a notification when a download finishes")
        lay.addWidget(QPushButton("Open downloads panel", clicked=lambda: (self.accept(), self.win.side.show_page(1))))

    def about(self, lay):
        for text in (f"<h2>VeilBrowser {VERSION}</h2>",
                     f"Python {platform.python_version()}, Qt {QT_VERSION_STR}, PyQt {PYQT_VERSION_STR}",
                     "An unaudited learning project. Not affiliated with the Tor Project. No telemetry.",
                     "Licences: PyQt6 (GPL v3), Qt (LGPL/GPL), Tor (BSD 3-clause)."):
            label = QLabel(text, wordWrap=True)
            lay.addWidget(label)
