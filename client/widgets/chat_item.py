import requests
from collections import deque
from datetime import datetime
from PyQt6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel, QSizePolicy
from PyQt6.QtCore import Qt, QSize, QObject, QThread, pyqtSignal
from PyQt6.QtGui import QPainter, QBrush, QColor, QFont, QPen, QPixmap, QPainterPath

from client.utils import safe_extract_user, display_name, is_chat_muted, format_mute_expiration
from client.icons import render_svg_pixmap, SVG_BELL_OFF

# Avatar loading is shared and bounded. Every chat row used to start its own
# download thread on every re-render, and failures were never remembered, so a
# few hundred concurrent HTTP threads could pile up and take the app down.
MAX_CONCURRENT_AVATARS = 6


class AvatarDownloaderThread(QThread):
    avatar_loaded = pyqtSignal(bytes, str)  # data, chat_id
    avatar_missing = pyqtSignal(str)        # chat_id

    def __init__(self, chat_id: str, parent=None):
        super().__init__(parent)
        self.chat_id = chat_id

    def run(self):
        try:
            import urllib.parse
            from client.config import config
            headers = {}
            if config.auth_token:
                headers["x-auth-token"] = config.auth_token
            safe_cid = urllib.parse.quote(str(self.chat_id), safe="")

            # 1. Try direct avatar stream endpoint
            res = requests.get(f"{config.host_url}/api/chats/{safe_cid}/avatar", headers=headers, timeout=10)
            if res.status_code == 200 and res.content and len(res.content) > 100:
                self.avatar_loaded.emit(res.content, self.chat_id)
                return

            # 2. Fallback to profile-pic URL
            res2 = requests.get(f"{config.host_url}/api/chats/{safe_cid}/profile-pic", headers=headers, timeout=8)
            if res2.status_code == 200:
                pic_url = res2.json().get("url")
                if pic_url:
                    img_res = requests.get(pic_url, timeout=8)
                    if img_res.status_code == 200 and img_res.content and len(img_res.content) > 100:
                        self.avatar_loaded.emit(img_res.content, self.chat_id)
                        return
        except Exception:
            pass
        self.avatar_missing.emit(self.chat_id)


class _AvatarFetcher(QObject):
    """
    One download per chat, at most MAX_CONCURRENT_AVATARS at a time, with both
    hits and misses remembered so re-renders cost nothing.
    """

    avatar_ready = pyqtSignal(str, bytes)  # chat_id, image data

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cache = {}        # chat_id -> image bytes
        self._missing = set()   # chats known to have no avatar
        self._inflight = {}     # chat_id -> AvatarDownloaderThread
        self._queue = deque()
        self._queued = set()

    def cached(self, chat_id: str):
        return self._cache.get(chat_id)

    def request(self, chat_id: str, force: bool = False):
        """Returns cached bytes immediately, or queues a download and returns None."""
        if not chat_id:
            return None
        if force:
            self._cache.pop(chat_id, None)
            self._missing.discard(chat_id)

        data = self._cache.get(chat_id)
        if data is not None:
            return data
        if chat_id in self._missing or chat_id in self._inflight or chat_id in self._queued:
            return None

        self._queue.append(chat_id)
        self._queued.add(chat_id)
        self._pump()
        return None

    def _pump(self):
        from client.thread_utils import safe_start_thread
        while self._queue and len(self._inflight) < MAX_CONCURRENT_AVATARS:
            chat_id = self._queue.popleft()
            self._queued.discard(chat_id)
            if chat_id in self._inflight or chat_id in self._cache:
                continue
            # Deliberately unparented: a QThread destroyed with its parent
            # widget while still running aborts the process.
            thread = AvatarDownloaderThread(chat_id)
            thread.avatar_loaded.connect(self._on_loaded)
            thread.avatar_missing.connect(self._missing.add)
            thread.finished.connect(lambda cid=chat_id: self._on_done(cid))
            self._inflight[chat_id] = thread
            safe_start_thread(thread)

    def _on_loaded(self, data: bytes, chat_id: str):
        self._cache[chat_id] = data
        self._missing.discard(chat_id)
        self.avatar_ready.emit(chat_id, data)

    def _on_done(self, chat_id: str):
        self._inflight.pop(chat_id, None)
        self._pump()

    def clear(self):
        self._cache.clear()
        self._missing.clear()


_FETCHER = None


def avatar_fetcher() -> _AvatarFetcher:
    """Created on first use, so it never predates the QApplication."""
    global _FETCHER
    if _FETCHER is None:
        _FETCHER = _AvatarFetcher()
    return _FETCHER


def clear_avatar_cache():
    avatar_fetcher().clear()


class AvatarWidget(QWidget):
    def __init__(self, name: str = "", is_group: bool = False, parent=None, colour_seed: str = ""):
        super().__init__(parent)
        self.name = name
        self.is_group = is_group
        # Colour is keyed off this rather than the name, so contacts whose name
        # could not be resolved still get distinct avatars.
        self.colour_seed = colour_seed
        self.pixmap = None
        self._chat_id = ""
        self._fetcher_connected = False
        self.setFixedSize(42, 42)

    def set_name(self, name: str):
        self.name = name
        self.update()

    def set_pixmap(self, pixmap: QPixmap):
        self.pixmap = pixmap
        self.update()

    def load_avatar(self, chat_id: str, force_reload: bool = False):
        if not chat_id:
            return
        self._chat_id = chat_id

        fetcher = avatar_fetcher()
        if not self._fetcher_connected:
            # Qt drops this connection automatically when the widget dies, so a
            # late download can never reach a destroyed row.
            fetcher.avatar_ready.connect(self._on_fetch_ready)
            self._fetcher_connected = True

        if not force_reload and self.pixmap and not self.pixmap.isNull():
            return

        data = fetcher.request(chat_id, force=force_reload)
        if data is not None:
            self._apply_avatar(data)

    def _on_fetch_ready(self, chat_id: str, data: bytes):
        if chat_id == self._chat_id:
            self._apply_avatar(data)

    def _apply_avatar(self, data: bytes):
        pix = QPixmap()
        if pix.loadFromData(data):
            self.set_pixmap(pix)

    def _get_initials(self) -> str:
        if not self.name:
            return "G" if self.is_group else "?"
        parts = self.name.strip().split()
        if len(parts) >= 2:
            return (parts[0][0] + parts[1][0]).upper()
        return self.name[:2].upper()

    def _get_bg_color(self) -> QColor:
        palette = [
            QColor("#5c4e45"), # Natura brown
            QColor("#2d5a7b"), # Slate blue
            QColor("#2e6930"), # Forest green
            QColor("#7b4b28"), # Rust
            QColor("#5c3566"), # Purple
            QColor("#3465a4"), # Blue
            QColor("#888a85"), # Gray
            QColor("#c4a000"), # Gold
        ]
        seed = self.colour_seed or self.name
        val = sum(ord(c) for c in seed) if seed else 0
        return palette[val % len(palette)]

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = self.rect().adjusted(1, 1, -1, -1)
        if self.pixmap and not self.pixmap.isNull():
            path = QPainterPath()
            path.addEllipse(rect.toRectF())
            painter.setClipPath(path)
            scaled = self.pixmap.scaled(rect.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            x_off = (scaled.width() - rect.width()) // 2
            y_off = (scaled.height() - rect.height()) // 2
            painter.drawPixmap(rect.x() - x_off, rect.y() - y_off, scaled)
        else:
            bg_color = self._get_bg_color()
            painter.setBrush(QBrush(bg_color))
            painter.setPen(QPen(QColor("#000000"), 1))
            painter.drawEllipse(rect)

            painter.setPen(QColor("#ffffff"))
            font = QFont("Fira Sans", 10, QFont.Weight.Bold)
            painter.setFont(font)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._get_initials())


class ChatItemWidget(QWidget):
    def __init__(self, chat_data: dict, parent=None):
        super().__init__(parent)
        self.chat_data = chat_data
        self._init_ui()

    def _init_ui(self):
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(8, 6, 8, 6)
        self.layout.setSpacing(10)

        # Avatar
        name = display_name(self.chat_data)
        self.setToolTip(str(self.chat_data.get("id") or ""))
        is_group = self.chat_data.get("isGroup", False)
        self.avatar = AvatarWidget(
            name=name, is_group=is_group,
            colour_seed=str(self.chat_data.get("id") or ""),
        )
        self.layout.addWidget(self.avatar)

        # Text column (Name + Last msg)
        text_layout = QVBoxLayout()
        text_layout.setSpacing(2)
        text_layout.setContentsMargins(0, 0, 0, 0)

        # Top row: Name & Time
        top_row = QHBoxLayout()
        top_row.setSpacing(6)

        self.name_label = QLabel(name)
        self.name_label.setStyleSheet("font-weight: bold; color: #e0e2e8; font-size: 10pt;")
        self.name_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        top_row.addWidget(self.name_label, 1)

        last_msg = self.chat_data.get("lastMessage")
        ts = self.chat_data.get("timestamp") or 0
        if last_msg and isinstance(last_msg, dict) and last_msg.get("timestamp"):
            if last_msg.get("timestamp") > ts:
                ts = last_msg.get("timestamp")

        self.time_label = QLabel(self._format_timestamp(ts))
        self.time_label.setStyleSheet("color: #8c929a; font-size: 8pt; white-space: nowrap;")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top_row.addWidget(self.time_label, 0)
        text_layout.addLayout(top_row)

        # Bottom row: Last message preview & Unread badge
        bot_row = QHBoxLayout()
        bot_row.setSpacing(6)

        last_msg_text = self._format_last_msg(last_msg)
        self.msg_label = QLabel(last_msg_text)
        self.msg_label.setStyleSheet("color: #919191; font-size: 9pt;")
        self.msg_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bot_row.addWidget(self.msg_label, 1)

        # Mute indicator icon
        self.mute_icon_lbl = QLabel()
        self.mute_icon_lbl.setFixedSize(14, 14)
        self.mute_icon_lbl.setPixmap(render_svg_pixmap(SVG_BELL_OFF, "#8c929a", 14))
        self.mute_icon_lbl.setScaledContents(True)
        muted = is_chat_muted(self.chat_data)
        self.mute_icon_lbl.setVisible(muted)
        if muted:
            self.mute_icon_lbl.setToolTip(format_mute_expiration(self.chat_data.get("muteExpiration")))
        bot_row.addWidget(self.mute_icon_lbl, 0)

        unread = self.chat_data.get("unreadCount", 0)
        self.unread_label = QLabel(str(unread) if unread > 0 else "")
        self._update_unread_badge_style(unread, muted)
        self.unread_label.setVisible(unread > 0)
        bot_row.addWidget(self.unread_label, 0)

        text_layout.addLayout(bot_row)
        self.layout.addLayout(text_layout)
        self._load_avatar()

    def _update_unread_badge_style(self, unread: int, muted: bool):
        bg_color = "#50555e" if muted else "#5c4e45"
        self.unread_label.setStyleSheet(
            f"background-color: {bg_color}; color: #ffffff; font-weight: bold; "
            "font-size: 8pt; border-radius: 9px; padding: 1px 6px; min-width: 14px; text-align: center;"
        )

    def _load_avatar(self):
        # The avatar widget owns loading; it shares the bounded fetcher and its
        # own cache, so re-rendering the list costs no extra requests.
        chat_id = self.chat_data.get("id")
        if chat_id:
            self.avatar.load_avatar(chat_id)

    def update_data(self, chat_data: dict):
        self.chat_data = chat_data
        name = display_name(chat_data)
        self.setToolTip(str(chat_data.get("id") or ""))
        self.avatar.set_name(name)
        self.name_label.setText(name)
        
        last_msg = chat_data.get("lastMessage")
        ts = chat_data.get("timestamp") or 0
        if last_msg and isinstance(last_msg, dict) and last_msg.get("timestamp"):
            if last_msg.get("timestamp") > ts:
                ts = last_msg.get("timestamp")

        self.time_label.setText(self._format_timestamp(ts))
        self.msg_label.setText(self._format_last_msg(last_msg))

        muted = is_chat_muted(chat_data)
        self.mute_icon_lbl.setVisible(muted)
        if muted:
            self.mute_icon_lbl.setToolTip(format_mute_expiration(chat_data.get("muteExpiration")))

        unread = chat_data.get("unreadCount", 0)
        self.unread_label.setText(str(unread) if unread > 0 else "")
        self._update_unread_badge_style(unread, muted)
        self.unread_label.setVisible(unread > 0)
        self._load_avatar()

    def _format_timestamp(self, ts) -> str:
        if not ts:
            return ""
        try:
            val = float(ts)
            if val > 10000000000:
                val = val / 1000.0
            dt = datetime.fromtimestamp(val)
            now = datetime.now()
            if dt.date() == now.date():
                return dt.strftime("%I:%M %p").lstrip("0")
            elif (now.date() - dt.date()).days == 1:
                return "Yesterday"
            elif 0 < (now.date() - dt.date()).days < 7:
                return dt.strftime("%a")
            else:
                return dt.strftime("%d/%m/%y")
        except Exception:
            return ""

    def _format_last_msg(self, last_msg: dict) -> str:
        if not last_msg:
            return ""
        prefix = "You: " if last_msg.get("fromMe") else ""
        msg_type = last_msg.get("type", "chat")
        body = last_msg.get("body", "")

        if msg_type == "image":
            return prefix + "[Photo]"
        elif msg_type in ("audio", "ptt"):
            return prefix + "[Voice Note]"
        elif msg_type == "video":
            return prefix + "[Video]"
        elif msg_type == "document":
            return prefix + "[Document]"
        elif msg_type == "sticker":
            return prefix + "[Sticker]"
        elif msg_type == "location":
            return prefix + "[Location]"

        clean_body = body.replace("\n", " ").strip()
        if len(clean_body) > 30:
            clean_body = clean_body[:30] + "..."
        return prefix + clean_body
