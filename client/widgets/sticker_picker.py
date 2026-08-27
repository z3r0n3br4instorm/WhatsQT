"""
Sticker Picker and Favorites Manager for WhatsQT.
Allows picking, sending, and managing favorite and synced WhatsApp stickers.
"""

import os
import json
import base64
import requests
from PyQt6.QtWidgets import (
    QWidget, QDialog, QVBoxLayout, QHBoxLayout, QTabWidget,
    QScrollArea, QGridLayout, QLabel, QPushButton, QMenu, QMessageBox
)
from PyQt6.QtCore import Qt, pyqtSignal, QSize, QThread
from PyQt6.QtGui import QPixmap, QCursor, QPainter

from client.config import config
from client.api import api
from client.icons import get_icon, SVG_STICKER, SVG_STAR, SVG_REFRESH
from client.theme import current_theme

STARRED_STICKERS_FILE = os.path.expanduser("~/.config/whatsqt/starred_stickers.json")

def load_starred_stickers() -> list:
    if os.path.exists(STARRED_STICKERS_FILE):
        try:
            with open(STARRED_STICKERS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []

def save_starred_sticker(sticker_data: dict):
    os.makedirs(os.path.dirname(STARRED_STICKERS_FILE), exist_ok=True)
    current = load_starred_stickers()
    s_id = sticker_data.get("id")
    if not any(s.get("id") == s_id for s in current):
        current.append(sticker_data)
        with open(STARRED_STICKERS_FILE, "w", encoding="utf-8") as f:
            json.dump(current, f, indent=2)

def remove_starred_sticker(s_id: str):
    current = load_starred_stickers()
    filtered = [s for s in current if s.get("id") != s_id]
    with open(STARRED_STICKERS_FILE, "w", encoding="utf-8") as f:
        json.dump(filtered, f, indent=2)


class StickerFetcherThread(QThread):
    stickers_loaded = pyqtSignal(list)

    def run(self):
        try:
            headers = {}
            if config.auth_token:
                headers["x-auth-token"] = config.auth_token
            res = requests.get(f"{config.host_url}/api/stickers", headers=headers, timeout=8)
            if res.status_code == 200:
                stickers = res.json().get("stickers", [])
                self.stickers_loaded.emit(stickers)
                return
        except Exception:
            pass
        self.stickers_loaded.emit([])


from client.thread_utils import safe_start_thread

class SingleStickerDownloader(QThread):
    image_ready = pyqtSignal(bytes)

    def __init__(self, url: str, parent=None):
        super().__init__(parent)
        self.url = url

    def run(self):
        try:
            r = requests.get(self.url, timeout=6)
            if r.status_code == 200 and r.content:
                self.image_ready.emit(r.content)
        except Exception:
            pass


class SingleStickerItem(QLabel):
    clicked = pyqtSignal(dict)

    def __init__(self, sticker_info: dict, parent=None):
        super().__init__(parent)
        self.sticker_info = sticker_info
        self.setFixedSize(72, 72)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        from client.theme import current_theme
        theme = current_theme()

        self.setStyleSheet(f"""
            QLabel {{
                background-color: {theme.bg_card};
                border: 1px solid {theme.border_subtle};
                border-radius: 6px;
                padding: 4px;
            }}
            QLabel:hover {{
                background-color: {theme.bg_item_hover};
                border: 1px solid {theme.accent};
            }}
        """)
        self._load_image()

    def _load_image(self):
        base64_data = self.sticker_info.get("base64Data") or self.sticker_info.get("data")
        if base64_data:
            try:
                raw = base64.b64decode(base64_data.split(",")[-1])
                pix = QPixmap()
                if pix.loadFromData(raw):
                    self.setPixmap(pix.scaled(60, 60, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                    return
            except Exception:
                pass

        url = self.sticker_info.get("url")
        if url:
            downloader = SingleStickerDownloader(url, self)
            downloader.image_ready.connect(self._on_image_ready)
            safe_start_thread(downloader)
        else:
            self.setText("Sticker")

    def _on_image_ready(self, data: bytes):
        pix = QPixmap()
        if pix.loadFromData(data):
            self.setPixmap(pix.scaled(60, 60, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            self.sticker_info["base64Data"] = base64.b64encode(data).decode("ascii")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.sticker_info)


class StickerPickerPopover(QDialog):
    sticker_selected = pyqtSignal(dict) # sticker info

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setFixedSize(360, 420)
        self.setObjectName("stickerPopover")

        from client.theme import current_theme
        theme = current_theme()

        self.setStyleSheet(f"""
            QDialog#stickerPopover {{
                background-color: {theme.bg_window};
                border: 1px solid {theme.border};
                border-radius: {theme.border_radius};
            }}
            QTabWidget::pane {{
                border: 1px solid {theme.border_subtle};
                background-color: {theme.bg_chat};
                border-radius: 4px;
            }}
            QTabBar::tab {{
                background-color: {theme.bg_card};
                color: {theme.text_secondary};
                padding: 6px 14px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                font-size: 9pt;
                font-weight: bold;
            }}
            QTabBar::tab:selected {{
                background-color: {theme.accent};
                color: {theme.accent_text};
            }}
        """)
        self._init_ui()

    def _init_ui(self):
        from client.theme import current_theme
        theme = current_theme()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # Header
        hdr = QHBoxLayout()
        title = QLabel("Stickers")
        title.setStyleSheet(f"font-weight: bold; font-size: 10pt; color: {theme.text_primary};")
        hdr.addWidget(title)
        hdr.addStretch()

        sync_btn = QPushButton()
        sync_btn.setIcon(get_icon(SVG_REFRESH, theme.text_secondary, theme.text_primary, 16))
        sync_btn.setToolTip("Sync latest stickers from WhatsApp")
        sync_btn.setFixedSize(26, 26)
        sync_btn.setStyleSheet(f"background: {theme.bg_card}; border: 1px solid {theme.border_subtle}; border-radius: 4px;")
        sync_btn.clicked.connect(self.fetch_stickers)
        hdr.addWidget(sync_btn)

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(24, 24)
        close_btn.setStyleSheet(f"background: transparent; border: none; color: {theme.text_muted}; font-weight: bold;")
        close_btn.clicked.connect(self.close)
        hdr.addWidget(close_btn)

        layout.addLayout(hdr)

        # Tabs: Favorites, Synced / Recent
        self.tabs = QTabWidget()

        # Favorites Tab
        self.fav_container = QWidget()
        self.fav_grid = QGridLayout(self.fav_container)
        self.fav_grid.setContentsMargins(6, 6, 6, 6)
        self.fav_grid.setSpacing(6)
        fav_scroll = QScrollArea()
        fav_scroll.setWidgetResizable(True)
        fav_scroll.setWidget(self.fav_container)
        self.tabs.addTab(fav_scroll, "Favorites")

        # Synced Tab
        self.synced_container = QWidget()
        self.synced_grid = QGridLayout(self.synced_container)
        self.synced_grid.setContentsMargins(6, 6, 6, 6)
        self.synced_grid.setSpacing(6)
        synced_scroll = QScrollArea()
        synced_scroll.setWidgetResizable(True)
        synced_scroll.setWidget(self.synced_container)
        self.tabs.addTab(synced_scroll, "Recent / Synced")

        layout.addWidget(self.tabs)
        self.reload_favorites()
        self.fetch_stickers()

    def reload_favorites(self):
        # Clear grid
        while self.fav_grid.count():
            item = self.fav_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        favorites = load_starred_stickers()
        if not favorites:
            empty_lbl = QLabel("No favorite stickers yet.\nRight-click any sticker in chat to star it!")
            empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_lbl.setStyleSheet(f"color: {current_theme().text_muted}; font-size: 8.5pt;")
            self.fav_grid.addWidget(empty_lbl, 0, 0, 1, 4)
            return

        for idx, fav in enumerate(favorites):
            item = SingleStickerItem(fav, self)
            item.clicked.connect(self._on_sticker_clicked)
            row = idx // 4
            col = idx % 4
            self.fav_grid.addWidget(item, row, col)

    def fetch_stickers(self):
        self._thread = StickerFetcherThread(self)
        self._thread.stickers_loaded.connect(self._on_synced_loaded)
        safe_start_thread(self._thread)

    def _on_synced_loaded(self, stickers: list):
        while self.synced_grid.count():
            item = self.synced_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not stickers:
            empty_lbl = QLabel("No stickers found on linked session.\nSend or receive stickers to sync.")
            empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_lbl.setStyleSheet(f"color: {current_theme().text_muted}; font-size: 8.5pt;")
            self.synced_grid.addWidget(empty_lbl, 0, 0, 1, 4)
            return

        for idx, s in enumerate(stickers):
            item = SingleStickerItem(s, self)
            item.clicked.connect(self._on_sticker_clicked)
            row = idx // 4
            col = idx % 4
            self.synced_grid.addWidget(item, row, col)

    def _on_sticker_clicked(self, sticker_info: dict):
        self.sticker_selected.emit(sticker_info)
        self.close()

    def closeEvent(self, event):
        event.accept()
        if self.parent():
            top = self.parent().window()
            if top and top.isVisible():
                top.raise_()
                top.activateWindow()

    def done(self, r):
        super().done(r)
        if self.parent():
            top = self.parent().window()
            if top and top.isVisible():
                top.raise_()
                top.activateWindow()
