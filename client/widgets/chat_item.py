import requests
from datetime import datetime
from PyQt6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel, QSizePolicy
from PyQt6.QtCore import Qt, QSize, QThread, pyqtSignal
from PyQt6.QtGui import QPainter, QBrush, QColor, QFont, QPen, QPixmap, QPainterPath

_AVATAR_CACHE = {}

def clear_avatar_cache():
    global _AVATAR_CACHE
    _AVATAR_CACHE.clear()

class AvatarDownloaderThread(QThread):
    avatar_loaded = pyqtSignal(bytes, str) # data, chat_id

    def __init__(self, chat_id: str, force_reload: bool = False, parent=None):
        super().__init__(parent)
        self.chat_id = chat_id
        self.force_reload = force_reload

    def run(self):
        if not self.force_reload and self.chat_id in _AVATAR_CACHE:
            self.avatar_loaded.emit(_AVATAR_CACHE[self.chat_id], self.chat_id)
            return
        try:
            from client.config import config
            headers = {}
            if config.auth_token:
                headers["x-auth-token"] = config.auth_token
            # 1. Try direct avatar stream endpoint
            res = requests.get(f"{config.host_url}/api/chats/{self.chat_id}/avatar", headers=headers, timeout=6)
            if res.status_code == 200 and res.content and len(res.content) > 100:
                _AVATAR_CACHE[self.chat_id] = res.content
                self.avatar_loaded.emit(res.content, self.chat_id)
                return
            
            # 2. Fallback to profile-pic URL
            res2 = requests.get(f"{config.host_url}/api/chats/{self.chat_id}/profile-pic", headers=headers, timeout=5)
            if res2.status_code == 200:
                pic_url = res2.json().get("url")
                if pic_url:
                    img_res = requests.get(pic_url, timeout=5)
                    if img_res.status_code == 200 and img_res.content:
                        _AVATAR_CACHE[self.chat_id] = img_res.content
                        self.avatar_loaded.emit(img_res.content, self.chat_id)
        except Exception:
            pass


class AvatarWidget(QWidget):
    def __init__(self, name: str = "", is_group: bool = False, parent=None):
        super().__init__(parent)
        self.name = name
        self.is_group = is_group
        self.pixmap = None
        self._thread = None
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
        if not force_reload and chat_id in _AVATAR_CACHE:
            pix = QPixmap()
            if pix.loadFromData(_AVATAR_CACHE[chat_id]):
                self.set_pixmap(pix)
            return
        from client.thread_utils import safe_start_thread
        self._thread = AvatarDownloaderThread(chat_id, force_reload=force_reload, parent=self)
        self._thread.avatar_loaded.connect(self._on_avatar_data)
        safe_start_thread(self._thread)

    def _on_avatar_data(self, data: bytes, chat_id: str):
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
        val = sum(ord(c) for c in self.name) if self.name else 0
        return palette[val % len(palette)]

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect().adjusted(1, 1, -1, -1)
        if self.pixmap and not self.pixmap.isNull():
            path = QPainterPath()
            path.addEllipse(rect.toRectF())
            painter.setClipPath(path)
            painter.drawPixmap(rect, self.pixmap)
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
        self._avatar_thread = None
        self._init_ui()

    def _init_ui(self):
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(8, 6, 8, 6)
        self.layout.setSpacing(10)

        # Avatar
        name = self.chat_data.get("name", "Unknown")
        is_group = self.chat_data.get("isGroup", False)
        self.avatar = AvatarWidget(name=name, is_group=is_group)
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

        unread = self.chat_data.get("unreadCount", 0)
        self.unread_label = QLabel(str(unread) if unread > 0 else "")
        self.unread_label.setStyleSheet(
            "background-color: #5c4e45; color: #ffffff; font-weight: bold; "
            "font-size: 8pt; border-radius: 9px; padding: 1px 6px; min-width: 14px; text-align: center;"
        )
        self.unread_label.setVisible(unread > 0)
        bot_row.addWidget(self.unread_label, 0)

        text_layout.addLayout(bot_row)
        self.layout.addLayout(text_layout)
        self._load_avatar()

    def _load_avatar(self):
        chat_id = self.chat_data.get("id")
        if not chat_id:
            return
        if chat_id in _AVATAR_CACHE:
            pix = QPixmap()
            if pix.loadFromData(_AVATAR_CACHE[chat_id]):
                self.avatar.set_pixmap(pix)
            return
        from client.thread_utils import safe_start_thread
        self._avatar_thread = AvatarDownloaderThread(chat_id, self)
        self._avatar_thread.avatar_loaded.connect(self._on_avatar_loaded)
        safe_start_thread(self._avatar_thread)

    def _on_avatar_loaded(self, data: bytes, chat_id: str):
        if self.chat_data.get("id") == chat_id:
            pix = QPixmap()
            if pix.loadFromData(data):
                self.avatar.set_pixmap(pix)

    def update_data(self, chat_data: dict):
        self.chat_data = chat_data
        name = chat_data.get("name", "Unknown")
        self.avatar.set_name(name)
        self.name_label.setText(name)
        
        last_msg = chat_data.get("lastMessage")
        ts = chat_data.get("timestamp") or 0
        if last_msg and isinstance(last_msg, dict) and last_msg.get("timestamp"):
            if last_msg.get("timestamp") > ts:
                ts = last_msg.get("timestamp")

        self.time_label.setText(self._format_timestamp(ts))
        self.msg_label.setText(self._format_last_msg(last_msg))
        unread = chat_data.get("unreadCount", 0)
        self.unread_label.setText(str(unread) if unread > 0 else "")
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
