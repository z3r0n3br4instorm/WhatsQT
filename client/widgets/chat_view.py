"""
Active Chat Conversation View for WhatsQT.
Renders message bubbles, attachments, input bar, reply banner, and header using native Qt elements.
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTextEdit,
    QPushButton, QScrollArea, QFrame, QFileDialog, QMessageBox,
    QApplication, QDialog, QLineEdit, QMenu
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, QEvent, QSize, QMimeData
from PyQt6.QtGui import QKeyEvent, QIcon, QPixmap, QImage, QCursor, QAction

from client.api import api
from client.widgets.chat_item import AvatarWidget
from client.widgets.message_bubble import MessageBubble
from client.utils import safe_extract_user, display_name, sender_label, is_chat_muted, format_mute_expiration

import os
import time

class MessageSenderThread(QThread):
    sent = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, chat_id: str, body: str, quoted_id: str = None):
        super().__init__()
        self.chat_id = chat_id
        self.body = body
        self.quoted_id = quoted_id

    def run(self):
        try:
            res = api.send_message(self.chat_id, self.body, self.quoted_id)
            msg_obj = res.get("message")
            if not isinstance(msg_obj, dict) or not msg_obj:
                msg_obj = {
                    "id": f"sent_{int(time.time() * 1000)}",
                    "fromMe": True,
                    "to": self.chat_id,
                    "from": "me",
                    "body": self.body,
                    "type": "chat",
                    "timestamp": int(time.time()),
                    "hasMedia": False,
                    "ack": 1
                }
            self.sent.emit(msg_obj)
        except Exception as e:
            self.failed.emit(str(e))


class MediaSenderThread(QThread):
    sent = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, chat_id: str, file_path: str, caption: str = "", is_audio: bool = False, quoted_id: str = None):
        super().__init__()
        self.chat_id = chat_id
        self.file_path = file_path
        self.caption = caption
        self.is_audio = is_audio
        self.quoted_id = quoted_id

    def run(self):
        try:
            res = api.send_media(self.chat_id, self.file_path, self.caption, is_audio=self.is_audio, quoted_msg_id=self.quoted_id)
            msg_obj = res.get("message")
            if not isinstance(msg_obj, dict) or not msg_obj:
                msg_obj = {
                    "id": f"sent_{int(time.time() * 1000)}",
                    "fromMe": True,
                    "to": self.chat_id,
                    "from": "me",
                    "body": self.caption or ("[Voice Note]" if self.is_audio else "[Media]"),
                    "type": "audio" if self.is_audio else "document",
                    "timestamp": int(time.time()),
                    "hasMedia": True,
                    "ack": 1
                }
            self.sent.emit(msg_obj)
        except Exception as e:
            self.failed.emit(str(e))


class MessagesLoaderThread(QThread):
    messages_loaded = pyqtSignal(list, str) # messages, chat_id
    error_occurred = pyqtSignal(str, str) # error, chat_id

    def __init__(self, chat_id: str, limit: int = 50):
        super().__init__()
        self.chat_id = chat_id
        self.limit = limit

    def run(self):
        try:
            msgs = api.get_messages(self.chat_id, self.limit)
            self.messages_loaded.emit(msgs, self.chat_id)
        except Exception as e:
            self.error_occurred.emit(str(e), self.chat_id)


class ImagePasteDialog(QDialog):
    def __init__(self, file_path: str, default_caption: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Send Image")
        self.file_path = file_path
        self.setFixedSize(380, 420)

        from client.theme import current_theme
        theme = current_theme()

        self.setStyleSheet(f"""
            QDialog {{
                background-color: {theme.bg_window};
                border: 1px solid {theme.border};
                border-radius: {theme.border_radius};
            }}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        title = QLabel("Send Pasted Image")
        title.setStyleSheet(f"font-weight: bold; font-size: 11pt; color: {theme.text_primary};")
        layout.addWidget(title)

        preview_lbl = QLabel()
        preview_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview_lbl.setStyleSheet(f"background: {theme.bg_card}; border: 1px solid {theme.border_subtle}; border-radius: 4px; padding: 4px;")
        pix = QPixmap(file_path)
        if not pix.isNull():
            scaled = pix.scaled(340, 230, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            preview_lbl.setPixmap(scaled)
        layout.addWidget(preview_lbl)

        self.caption_edit = QLineEdit()
        self.caption_edit.setPlaceholderText("Add a caption...")
        self.caption_edit.setText(default_caption)
        layout.addWidget(self.caption_edit)

        btn_box = QHBoxLayout()
        btn_box.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_box.addWidget(cancel_btn)

        send_btn = QPushButton("Send")
        send_btn.setObjectName("primaryButton")
        send_btn.clicked.connect(self.accept)
        btn_box.addWidget(send_btn)

        layout.addLayout(btn_box)

    def get_caption(self) -> str:
        return self.caption_edit.text().strip()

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


class ChatInputEdit(QTextEdit):
    send_requested = pyqtSignal()
    escape_pressed = pyqtSignal()
    image_pasted = pyqtSignal(str) # file_path

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptRichText(False)
        self.setPlaceholderText("Type a message... (Enter to send, Shift+Enter for newline)")
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().contentsChanged.connect(self._adjust_height)
        self.setFixedHeight(36)

    def _adjust_height(self):
        doc = self.document()
        content_h = int(doc.size().height()) + 14
        new_h = max(36, min(content_h, 120))
        if self.height() != new_h:
            self.setFixedHeight(new_h)

    def insertFromMimeData(self, source: QMimeData):
        if source.hasImage():
            image = source.imageData()
            if image:
                import tempfile
                qimg = QImage(image)
                if not qimg.isNull():
                    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
                    temp_path = temp_file.name
                    temp_file.close()
                    qimg.save(temp_path, "PNG")
                    self.image_pasted.emit(temp_path)
                    return
        elif source.hasUrls():
            urls = source.urls()
            for url in urls:
                if url.isLocalFile():
                    local_path = url.toLocalFile()
                    ext = local_path.lower().split(".")[-1]
                    if ext in ("png", "jpg", "jpeg", "webp", "gif", "pdf", "mp4", "doc", "docx", "zip"):
                        self.image_pasted.emit(local_path)
                        return
        super().insertFromMimeData(source)

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape:
            self.escape_pressed.emit()
        elif event.key() == Qt.Key.Key_Return or event.key() == Qt.Key.Key_Enter:
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                super().keyPressEvent(event)
            else:
                self.send_requested.emit()
        else:
            super().keyPressEvent(event)


def normalize_msg_id(raw_id) -> str:
    if not raw_id:
        return ""
    if isinstance(raw_id, dict):
        if "id" in raw_id and isinstance(raw_id["id"], str):
            return normalize_msg_id(raw_id["id"])
        if "_serialized" in raw_id and isinstance(raw_id["_serialized"], str):
            return normalize_msg_id(raw_id["_serialized"])
        return str(raw_id)
    raw_str = str(raw_id).strip()
    if "_" in raw_str:
        parts = raw_str.split("_")
        if len(parts) >= 3:
            return parts[2]
    return raw_str


class ChatView(QWidget):
    message_sent = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("chatView")
        self.active_chat = None
        self.active_messages = []
        self.message_bubbles = {} # norm_id/raw_id/temp_id -> MessageBubble
        self.reply_to_msg = None
        self.all_chats = []
        self._threads = []
        self._msg_loader = None
        self._voice_proc = None
        self._voice_file = None
        self._voice_secs = 0
        from PyQt6.QtCore import QTimer
        self._voice_timer = QTimer(self)
        self._voice_timer.setInterval(1000)
        self._voice_timer.timeout.connect(self._update_voice_timer)
        self._init_ui()
        self.refresh_theme()

    def _init_ui(self):
        from client.theme import current_theme
        theme = current_theme()

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 1. Header Bar
        self.header_frame = QFrame()
        self.header_frame.setObjectName("chatHeader")
        header_layout = QHBoxLayout(self.header_frame)
        header_layout.setContentsMargins(12, 6, 12, 6)
        header_layout.setSpacing(10)

        self.avatar = AvatarWidget()
        header_layout.addWidget(self.avatar)

        name_layout = QVBoxLayout()
        name_layout.setSpacing(1)
        self.contact_name_lbl = QLabel("Select a chat")
        self.contact_name_lbl.setObjectName("chatContactName")
        self.contact_name_lbl.setStyleSheet(f"font-weight: bold; font-size: 11pt; color: {theme.text_primary};")
        name_layout.addWidget(self.contact_name_lbl)

        self.contact_status_lbl = QLabel("")
        self.contact_status_lbl.setObjectName("chatContactStatus")
        self.contact_status_lbl.setStyleSheet(f"color: {theme.text_muted}; font-size: 8.5pt;")
        name_layout.addWidget(self.contact_status_lbl)
        header_layout.addLayout(name_layout)

        header_layout.addStretch()

        from client.icons import get_icon, SVG_BELL, SVG_BELL_OFF
        self.mute_btn = QPushButton()
        self.mute_btn.setObjectName("iconButton")
        self.mute_btn.setIcon(get_icon(SVG_BELL, theme.text_secondary, theme.text_primary, 18))
        self.mute_btn.setIconSize(QSize(18, 18))
        self.mute_btn.setToolTip("Mute Notifications")
        self.mute_btn.setFixedSize(32, 32)
        self.mute_btn.clicked.connect(self._on_mute_btn_clicked)
        header_layout.addWidget(self.mute_btn)

        self.sync_pic_btn = QPushButton("Sync Picture")
        self.sync_pic_btn.setToolTip("Sync contact picture")
        self.sync_pic_btn.setStyleSheet("padding: 4px 8px; font-size: 8.5pt;")
        self.sync_pic_btn.clicked.connect(self._sync_current_picture)
        header_layout.addWidget(self.sync_pic_btn)

        self.refresh_btn = QPushButton("Reload")
        self.refresh_btn.setStyleSheet("padding: 4px 10px; font-size: 9pt;")
        self.refresh_btn.clicked.connect(self._reload_messages)
        header_layout.addWidget(self.refresh_btn)

        main_layout.addWidget(self.header_frame)

        # Thin indeterminate loading bar
        from PyQt6.QtWidgets import QProgressBar
        self.loading_bar = QProgressBar()
        self.loading_bar.setFixedHeight(2)
        self.loading_bar.setTextVisible(False)
        self.loading_bar.setRange(0, 0)
        self.loading_bar.setVisible(False)
        main_layout.addWidget(self.loading_bar)

        # 2. Scroll Area for Messages
        self.scroll_area = QScrollArea()
        self.scroll_area.setObjectName("chatScrollArea")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.messages_container = QWidget()
        self.messages_container.setObjectName("messagesContainer")
        self.messages_layout = QVBoxLayout(self.messages_container)
        self.messages_layout.setContentsMargins(10, 10, 10, 10)
        self.messages_layout.setSpacing(6)
        self.messages_layout.addStretch(1)

        self.scroll_area.setWidget(self.messages_container)
        self.scroll_area.verticalScrollBar().rangeChanged.connect(self._on_scroll_range_changed)
        main_layout.addWidget(self.scroll_area)

        # 3. Quoted / Reply Banner (Hidden by default)
        self.reply_banner = QFrame()
        self.reply_banner.setObjectName("replyBanner")
        self.reply_banner.setVisible(False)
        reply_b_layout = QHBoxLayout(self.reply_banner)
        reply_b_layout.setContentsMargins(8, 4, 8, 4)

        self.reply_preview_lbl = QLabel("")
        self.reply_preview_lbl.setStyleSheet(f"color: {theme.text_primary}; font-size: 9pt;")
        reply_b_layout.addWidget(self.reply_preview_lbl)

        reply_b_layout.addStretch()

        self.cancel_reply_btn = QPushButton("✕")
        self.cancel_reply_btn.setFixedSize(24, 24)
        self.cancel_reply_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.cancel_reply_btn.setToolTip("Cancel Reply (Esc)")
        self.cancel_reply_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                font-size: 10pt;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #b71c1c;
                color: #ffffff;
                border-radius: 12px;
            }
        """)
        self.cancel_reply_btn.clicked.connect(self.clear_reply)
        reply_b_layout.addWidget(self.cancel_reply_btn)

        main_layout.addWidget(self.reply_banner)

        # 4. Input Bar (Compact, bottom-aligned with auto-expanding input)
        self.input_frame = QFrame()
        self.input_frame.setObjectName("inputFrame")
        input_layout = QHBoxLayout(self.input_frame)
        input_layout.setContentsMargins(10, 8, 10, 8)
        input_layout.setSpacing(6)
        input_layout.setAlignment(Qt.AlignmentFlag.AlignBottom)

        # Attach file button (SVG icon)
        from client.icons import get_icon, SVG_PAPERCLIP, SVG_SEND, SVG_STICKER, SVG_EMOJI
        self.attach_btn = QPushButton()
        self.attach_btn.setObjectName("iconButton")
        self.attach_btn.setIcon(get_icon(SVG_PAPERCLIP, theme.text_secondary, theme.text_primary, 20))
        self.attach_btn.setIconSize(QSize(20, 20))
        self.attach_btn.setToolTip("Attach File or Photo")
        self.attach_btn.setFixedSize(38, 38)
        self.attach_btn.clicked.connect(self._attach_file)
        input_layout.addWidget(self.attach_btn, alignment=Qt.AlignmentFlag.AlignBottom)

        # Sticker button (SVG icon)
        self.sticker_btn = QPushButton()
        self.sticker_btn.setObjectName("iconButton")
        self.sticker_btn.setIcon(get_icon(SVG_STICKER, theme.text_secondary, theme.text_primary, 20))
        self.sticker_btn.setIconSize(QSize(20, 20))
        self.sticker_btn.setToolTip("Stickers & Favorites")
        self.sticker_btn.setFixedSize(38, 38)
        self.sticker_btn.clicked.connect(self._toggle_sticker_picker)
        input_layout.addWidget(self.sticker_btn, alignment=Qt.AlignmentFlag.AlignBottom)

        # Emoji button (SVG icon)
        self.emoji_btn = QPushButton()
        self.emoji_btn.setObjectName("iconButton")
        self.emoji_btn.setIcon(get_icon(SVG_EMOJI, theme.text_secondary, theme.text_primary, 20))
        self.emoji_btn.setIconSize(QSize(20, 20))
        self.emoji_btn.setToolTip("Emoji Picker")
        self.emoji_btn.setFixedSize(38, 38)
        self.emoji_btn.clicked.connect(self._toggle_emoji_picker)
        input_layout.addWidget(self.emoji_btn, alignment=Qt.AlignmentFlag.AlignBottom)

        # Voice recording banner (Hidden by default)
        self.voice_rec_frame = QFrame()
        self.voice_rec_frame.setObjectName("voiceRecFrame")
        self.voice_rec_frame.setStyleSheet(f"""
            QFrame#voiceRecFrame {{
                background-color: {theme.bg_card};
                border: 1px solid #b71c1c;
                border-radius: 4px;
                padding: 2px 6px;
            }}
        """)
        self.voice_rec_frame.setVisible(False)
        vr_layout = QHBoxLayout(self.voice_rec_frame)
        vr_layout.setContentsMargins(8, 2, 8, 2)
        vr_layout.setSpacing(10)

        self.voice_rec_lbl = QLabel("🔴 Recording... 0:00")
        self.voice_rec_lbl.setStyleSheet("color: #ff5252; font-weight: bold; font-size: 10pt;")
        vr_layout.addWidget(self.voice_rec_lbl, 1)

        cancel_v_btn = QPushButton("Cancel")
        cancel_v_btn.clicked.connect(self._cancel_voice_recording)
        vr_layout.addWidget(cancel_v_btn)

        send_v_btn = QPushButton("Send Voice")
        send_v_btn.setObjectName("primaryButton")
        send_v_btn.clicked.connect(self._send_voice_recording)
        vr_layout.addWidget(send_v_btn)

        input_layout.addWidget(self.voice_rec_frame, 1, alignment=Qt.AlignmentFlag.AlignBottom)

        # Multiline dynamic auto-expanding text input
        self.input_edit = ChatInputEdit()
        self.input_edit.send_requested.connect(self._send_message)
        self.input_edit.escape_pressed.connect(self.clear_reply)
        self.input_edit.image_pasted.connect(self._on_image_pasted)
        input_layout.addWidget(self.input_edit, 1, alignment=Qt.AlignmentFlag.AlignBottom)

        # Voice note record button (SVG Mic icon)
        from client.icons import SVG_MIC
        self.mic_btn = QPushButton()
        self.mic_btn.setObjectName("iconButton")
        self.mic_btn.setIcon(get_icon(SVG_MIC, theme.text_secondary, theme.text_primary, 19))
        self.mic_btn.setIconSize(QSize(19, 19))
        self.mic_btn.setToolTip("Record Voice Note")
        self.mic_btn.setFixedSize(38, 38)
        self.mic_btn.clicked.connect(self._toggle_voice_recording)
        input_layout.addWidget(self.mic_btn, alignment=Qt.AlignmentFlag.AlignBottom)

        # Send button (SVG icon + Primary styling)
        self.send_btn = QPushButton()
        self.send_btn.setObjectName("sendButton")
        self.send_btn.setIcon(get_icon(SVG_SEND, theme.accent_text, theme.accent_text, 18))
        self.send_btn.setIconSize(QSize(18, 18))
        self.send_btn.setToolTip("Send Message (Enter)")
        self.send_btn.setFixedSize(44, 38)
        self.send_btn.clicked.connect(self._send_message)
        input_layout.addWidget(self.send_btn, alignment=Qt.AlignmentFlag.AlignBottom)

        main_layout.addWidget(self.input_frame)

    def refresh_theme(self):
        from client.theme import current_theme
        theme = current_theme()
        icon_col = theme.text_secondary
        icon_hover = theme.text_primary

        from client.icons import get_icon, SVG_PAPERCLIP, SVG_SEND, SVG_STICKER, SVG_EMOJI, SVG_MIC, SVG_BELL
        if hasattr(self, "attach_btn"):
            self.attach_btn.setIcon(get_icon(SVG_PAPERCLIP, icon_col, icon_hover, 20))
        if hasattr(self, "sticker_btn"):
            self.sticker_btn.setIcon(get_icon(SVG_STICKER, icon_col, icon_hover, 20))
        if hasattr(self, "emoji_btn"):
            self.emoji_btn.setIcon(get_icon(SVG_EMOJI, icon_col, icon_hover, 20))
        if hasattr(self, "mic_btn"):
            self.mic_btn.setIcon(get_icon(SVG_MIC, icon_col, icon_hover, 19))
        if hasattr(self, "send_btn"):
            self.send_btn.setIcon(get_icon(SVG_SEND, theme.accent_text, theme.accent_text, 18))
        if hasattr(self, "mute_btn"):
            self._update_mute_ui()

        from client.theme import apply_caps_font, apply_glow
        if hasattr(self, "contact_name_lbl"):
            self.contact_name_lbl.setStyleSheet(f"font-weight: bold; font-size: 11pt; color: {theme.text_primary};")
            apply_caps_font(self.contact_name_lbl, point_size=11, spacing=1.5)
        if hasattr(self, "contact_status_lbl"):
            self.contact_status_lbl.setStyleSheet(f"color: {theme.text_muted}; font-size: 8.5pt;")
        if hasattr(self, "reply_preview_lbl"):
            self.reply_preview_lbl.setStyleSheet(f"color: {theme.text_primary}; font-size: 9pt;")

        # Neon halo on the send button (and none of it on the regular themes)
        if hasattr(self, "send_btn"):
            apply_glow(self.send_btn, radius=22, strength=190)
        if hasattr(self, "avatar"):
            self.avatar.update()

        # Refresh all loaded message bubbles
        for bubble in self.message_bubbles.values():
            if hasattr(bubble, "refresh_theme"):
                bubble.refresh_theme()

    def _on_mute_btn_clicked(self):
        if not self.active_chat:
            return
        muted = is_chat_muted(self.active_chat)
        menu = QMenu(self)

        from client.icons import get_icon, SVG_BELL, SVG_BELL_OFF

        if muted:
            act_unmute = QAction(get_icon(SVG_BELL, "#4caf50", "#81c784", 16), "Unmute notifications", self)
            act_unmute.triggered.connect(self._unmute_chat)
            menu.addAction(act_unmute)
        else:
            act_8h = QAction("For 8 Hours", self)
            act_8h.triggered.connect(lambda: self._mute_chat(8 * 3600))
            menu.addAction(act_8h)

            act_1w = QAction("For 1 Week", self)
            act_1w.triggered.connect(lambda: self._mute_chat(7 * 24 * 3600))
            menu.addAction(act_1w)

            act_always = QAction("Always", self)
            act_always.triggered.connect(lambda: self._mute_chat(None))
            menu.addAction(act_always)

        menu.exec(self.mute_btn.mapToGlobal(self.mute_btn.rect().bottomLeft()))

    def _mute_chat(self, duration=None):
        if not self.active_chat:
            return
        chat_id = self.active_chat.get("id")
        if not chat_id:
            return
        from client.thread_utils import run_in_background
        def _task():
            try:
                api.mute_chat(chat_id, duration=duration)
            except Exception as e:
                print(f"[WhatsQT] Failed to mute chat {chat_id}:", e)
        run_in_background(_task)

        self.active_chat["isMuted"] = True
        self.active_chat["muteExpiration"] = (int(time.time()) + duration) if duration else -1
        self._update_mute_ui()

    def _unmute_chat(self):
        if not self.active_chat:
            return
        chat_id = self.active_chat.get("id")
        if not chat_id:
            return
        from client.thread_utils import run_in_background
        def _task():
            try:
                api.unmute_chat(chat_id)
            except Exception as e:
                print(f"[WhatsQT] Failed to unmute chat {chat_id}:", e)
        run_in_background(_task)

        self.active_chat["isMuted"] = False
        self.active_chat["muteExpiration"] = 0
        self._update_mute_ui()

    def _update_mute_ui(self):
        if not hasattr(self, "mute_btn"):
            return
        if not self.active_chat:
            self.mute_btn.setEnabled(False)
            return
        self.mute_btn.setEnabled(True)
        muted = is_chat_muted(self.active_chat)
        from client.icons import get_icon, SVG_BELL, SVG_BELL_OFF
        if muted:
            self.mute_btn.setIcon(get_icon(SVG_BELL_OFF, "#ff9800", "#ffb74d", 18))
            exp_text = format_mute_expiration(self.active_chat.get("muteExpiration"))
            self.mute_btn.setToolTip(f"{exp_text} (Click to unmute)")
        else:
            self.mute_btn.setIcon(get_icon(SVG_BELL, "#a0a6b0", "#ffffff", 18))
            self.mute_btn.setToolTip("Mute Notifications")

    def update_mute_state(self, is_muted: bool, mute_expiration: int):
        if self.active_chat:
            self.active_chat["isMuted"] = is_muted
            self.active_chat["muteExpiration"] = mute_expiration
            self._update_mute_ui()

    def load_chat(self, chat_data: dict):
        chat_id = chat_data.get("id")
        if not chat_id or chat_id == "status@broadcast" or chat_id.endswith("@broadcast"):
            return
        self.active_chat = chat_data
        name = display_name(chat_data)
        is_group = chat_data.get("isGroup", False)
        self.avatar.set_name(name)
        self.avatar.is_group = is_group
        self.avatar.load_avatar(chat_id)
        self.contact_name_lbl.setText(name)
        self.contact_status_lbl.setText("Group" if is_group else "Online")
        self._update_mute_ui()
        self.clear_reply()

        # Clear previous chat bubbles immediately
        self.message_bubbles.clear()
        self.active_messages.clear()
        while self.messages_layout.count() > 1:
            item = self.messages_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self.loading_bar.setVisible(True)
        self._reload_messages()

        if chat_id:
            api.mark_seen(chat_id)

    def _sync_current_picture(self):
        if self.active_chat:
            chat_id = self.active_chat.get("id")
            if chat_id:
                self.avatar.pixmap = None
                self.avatar.load_avatar(chat_id, force_reload=True)

    def _reload_messages(self):
        if not self.active_chat:
            return
        chat_id = self.active_chat.get("id")
        if not chat_id or chat_id == "status@broadcast" or chat_id.endswith("@broadcast"):
            return
        from client.thread_utils import safe_start_thread
        self._msg_loader = MessagesLoaderThread(chat_id, limit=50)
        self._msg_loader.messages_loaded.connect(self._on_messages_loaded)
        self._msg_loader.error_occurred.connect(lambda err, cid: print(f"Failed to load messages for {cid}: {err}"))
        safe_start_thread(self._msg_loader)

    def _on_messages_loaded(self, messages: list, chat_id: str):
        if self.active_chat and self.active_chat.get("id") == chat_id:
            self.loading_bar.setVisible(False)
            self._render_messages(messages)

    def _render_messages(self, messages: list):
        self.active_messages = messages
        self.message_bubbles.clear()
        
        # Clear existing bubbles except stretch
        while self.messages_layout.count() > 1:
            item = self.messages_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        is_group = self.active_chat.get("isGroup", False) if self.active_chat else False
        for msg in messages:
            raw_id = str(msg.get("id") or "")
            norm_id = normalize_msg_id(raw_id)
            bubble = MessageBubble(msg, is_group=is_group)
            bubble.reply_clicked.connect(self.set_reply_to)
            bubble.forward_clicked.connect(self._on_forward_message)
            bubble.delete_requested.connect(self._on_bubble_delete_requested)
            if norm_id:
                self.message_bubbles[norm_id] = bubble
            if raw_id:
                self.message_bubbles[raw_id] = bubble
            self.messages_layout.insertWidget(self.messages_layout.count() - 1, bubble)

        self._scroll_to_bottom()

    def append_message(self, msg: dict, animate: bool = False):
        chat_id = self.active_chat.get("id") if self.active_chat else None
        raw_id = str(msg.get("id") or "")
        norm_id = normalize_msg_id(raw_id)

        # 1. Update existing bubble if present
        if norm_id and norm_id in self.message_bubbles:
            self.message_bubbles[norm_id].update_message(msg)
            return
        if raw_id and raw_id in self.message_bubbles:
            self.message_bubbles[raw_id].update_message(msg)
            return

        # 2. Check if this is an outgoing message matching a pending optimistic bubble
        if msg.get("fromMe"):
            body = (msg.get("body") or "").strip()
            matched_temp_id = None
            for key, bubble in list(self.message_bubbles.items()):
                if key.startswith("sent_") or key.startswith("temp_"):
                    bubble_body = (bubble.msg_data.get("body") or "").strip()
                    if not body or bubble_body == body:
                        matched_temp_id = key
                        break
            
            if matched_temp_id:
                bubble = self.message_bubbles.pop(matched_temp_id)
                if "ack" not in msg or msg.get("ack", 0) < 1:
                    msg["ack"] = 1
                bubble.update_message(msg)
                if norm_id:
                    self.message_bubbles[norm_id] = bubble
                if raw_id:
                    self.message_bubbles[raw_id] = bubble
                return

        # 3. Check if belongs to active chat
        msg_from = str(msg.get("from") or "")
        msg_to = str(msg.get("to") or "")
        msg_author = str(msg.get("author") or "")
        active_id = str(chat_id or "")

        if active_id in (msg_from, msg_to, msg_author) or msg.get("fromMe"):
            is_group = self.active_chat.get("isGroup", False)
            bubble = MessageBubble(msg, is_group=is_group, animate=animate)
            bubble.reply_clicked.connect(self.set_reply_to)
            bubble.forward_clicked.connect(self._on_forward_message)
            bubble.delete_requested.connect(self._on_bubble_delete_requested)
            
            if norm_id:
                self.message_bubbles[norm_id] = bubble
            if raw_id:
                self.message_bubbles[raw_id] = bubble
                
            self.messages_layout.insertWidget(self.messages_layout.count() - 1, bubble)
            self.active_messages.append(msg)
            self._scroll_to_bottom()
            if not msg.get("fromMe"):
                api.mark_seen(chat_id)

    def _toggle_sticker_picker(self):
        if not self.active_chat:
            return
        if not hasattr(self, "_sticker_picker") or not self._sticker_picker:
            from client.widgets.sticker_picker import StickerPickerPopover
            self._sticker_picker = StickerPickerPopover(self)
            self._sticker_picker.sticker_selected.connect(self._send_sticker)
        
        btn_pos = self.sticker_btn.mapToGlobal(self.sticker_btn.rect().topLeft())
        popover_x = max(10, btn_pos.x() - 40)
        popover_y = max(10, btn_pos.y() - 430)
        self._sticker_picker.move(popover_x, popover_y)
        self._sticker_picker.reload_favorites()
        self._sticker_picker.show()

    def _send_sticker(self, sticker_info: dict):
        if not self.active_chat:
            return
        chat_id = self.active_chat.get("id")
        base64_data = sticker_info.get("base64Data") or sticker_info.get("data")
        if not base64_data:
            return

        temp_id = f"sent_{int(time.time() * 1000)}"
        optimistic_msg = {
            "id": temp_id,
            "fromMe": True,
            "to": chat_id,
            "from": "me",
            "body": "",
            "type": "sticker",
            "timestamp": int(time.time()),
            "hasMedia": True,
            "ack": 0
        }
        self.append_message(optimistic_msg, animate=True)

        class StickerSenderThread(QThread):
            sent = pyqtSignal(dict)
            failed = pyqtSignal(str)
            def __init__(self, cid, b64, parent=None):
                super().__init__(parent)
                self.cid = cid
                self.b64 = b64
            def run(self):
                try:
                    res = api.send_sticker(self.cid, self.b64)
                    msg_obj = res.get("message")
                    self.sent.emit(msg_obj or {})
                except Exception as e:
                    self.failed.emit(str(e))

        from client.thread_utils import safe_start_thread
        sender = StickerSenderThread(chat_id, base64_data, self)
        sender.sent.connect(lambda real_msg: self._on_message_sent(temp_id, real_msg))
        sender.failed.connect(lambda err: QMessageBox.warning(self, "Sticker Failed", f"Could not send sticker:\n{err}"))
        safe_start_thread(sender)

    def _toggle_emoji_picker(self):
        if not hasattr(self, "_emoji_picker") or not self._emoji_picker:
            from client.widgets.emoji_picker import EmojiPickerPopover
            self._emoji_picker = EmojiPickerPopover(self)
            self._emoji_picker.emoji_selected.connect(self._insert_emoji)
        
        btn_pos = self.emoji_btn.mapToGlobal(self.emoji_btn.rect().topLeft())
        popover_x = max(10, btn_pos.x() - 40)
        popover_y = max(10, btn_pos.y() - 390)
        self._emoji_picker.move(popover_x, popover_y)
        self._emoji_picker.show()

    def _insert_emoji(self, emoji_char: str):
        self.input_edit.insertPlainText(emoji_char)
        self.input_edit.setFocus()

    def _on_image_pasted(self, file_path: str):
        if not self.active_chat or not file_path:
            return
        top_window = self.window()
        current_caption = self.input_edit.toPlainText().strip()
        dlg = ImagePasteDialog(file_path, default_caption=current_caption, parent=top_window)
        res = dlg.exec()
        if top_window and top_window.isVisible():
            top_window.raise_()
            top_window.activateWindow()

        if res == QDialog.DialogCode.Accepted:
            caption = dlg.get_caption()
            quoted_id = self.reply_to_msg.get("id") if self.reply_to_msg else None
            quoted_copy = dict(self.reply_to_msg) if self.reply_to_msg else None
            self.input_edit.clear()
            self.input_edit._adjust_height()
            self.clear_reply()
            
            chat_id = self.active_chat.get("id")
            temp_id = f"sent_{int(time.time() * 1000)}"
            optimistic_msg = {
                "id": temp_id,
                "fromMe": True,
                "to": chat_id,
                "from": "me",
                "body": caption,
                "type": "image",
                "timestamp": int(time.time()),
                "hasMedia": True,
                "localFilePath": file_path,
                "quotedMsg": quoted_copy,
                "hasQuotedMsg": bool(quoted_copy),
                "ack": 0
            }
            self.append_message(optimistic_msg, animate=True)
            self.loading_bar.setVisible(True)

            from client.thread_utils import safe_start_thread
            sender = MediaSenderThread(chat_id, file_path, caption, quoted_id=quoted_id)
            def _on_sent_ok(real_msg):
                self.loading_bar.setVisible(False)
                self._on_message_sent(temp_id, real_msg)
            
            def _on_sent_fail(err):
                self.loading_bar.setVisible(False)
                self.update_message_ack(temp_id, -1)
                QMessageBox.warning(self.window(), "Send Failed", f"Could not send pasted image:\n{err}")

            sender.sent.connect(_on_sent_ok)
            sender.failed.connect(_on_sent_fail)
            safe_start_thread(sender)

    def update_message_ack(self, msg_id: str, ack: int):
        raw_id = str(msg_id or "")
        norm_id = normalize_msg_id(raw_id)
        if norm_id and norm_id in self.message_bubbles:
            self.message_bubbles[norm_id].update_ack(ack)
        elif raw_id and raw_id in self.message_bubbles:
            self.message_bubbles[raw_id].update_ack(ack)

    def _on_bubble_delete_requested(self, msg_data: dict, everyone: bool):
        msg_id = msg_data.get("id")
        if not msg_id:
            return

        from client.thread_utils import run_in_background
        def _task():
            try:
                api.delete_message(msg_id, everyone=everyone)
            except Exception as e:
                print(f"[WhatsQT] Failed to delete message {msg_id}:", e)

        run_in_background(_task)

        if everyone:
            self.update_message_deleted(msg_id, everyone=True, by_me=True)
        else:
            self._remove_bubble(msg_id)

    def update_message_deleted(self, msg_id: str, everyone: bool = False, by_me: bool = False):
        raw_id = str(msg_id or "")
        norm_id = normalize_msg_id(raw_id)

        bubble = None
        if norm_id and norm_id in self.message_bubbles:
            bubble = self.message_bubbles[norm_id]
        elif raw_id and raw_id in self.message_bubbles:
            bubble = self.message_bubbles[raw_id]

        if bubble:
            if everyone:
                bubble.mark_as_revoked(by_me=by_me)
            else:
                self._remove_bubble(raw_id)
        else:
            if not everyone:
                self._remove_bubble(raw_id)

    def _remove_bubble(self, msg_id: str):
        raw_id = str(msg_id or "")
        norm_id = normalize_msg_id(raw_id)

        bubble = None
        if norm_id and norm_id in self.message_bubbles:
            bubble = self.message_bubbles.pop(norm_id)
            self.message_bubbles.pop(raw_id, None)
        elif raw_id and raw_id in self.message_bubbles:
            bubble = self.message_bubbles.pop(raw_id)
            if norm_id:
                self.message_bubbles.pop(norm_id, None)

        if bubble:
            self.messages_layout.removeWidget(bubble)
            bubble.deleteLater()

        # Also remove from active_messages list
        self.active_messages = [
            m for m in self.active_messages
            if str(m.get("id") or "") != raw_id and normalize_msg_id(str(m.get("id") or "")) != norm_id
        ]

    def _on_scroll_range_changed(self, min_val, max_val):
        self.scroll_area.verticalScrollBar().setValue(max_val)

    def _scroll_to_bottom(self):
        sb = self.scroll_area.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _send_message(self):
        text = self.input_edit.toPlainText().strip()
        if not text or not self.active_chat:
            return

        chat_id = self.active_chat.get("id")
        quoted_id = self.reply_to_msg.get("id") if self.reply_to_msg else None
        quoted_copy = dict(self.reply_to_msg) if self.reply_to_msg else None

        self.input_edit.clear()
        self.input_edit._adjust_height()
        self.clear_reply()

        # Immediate optimistic bubble with quoted reply preview
        temp_id = f"sent_{int(time.time() * 1000)}"
        optimistic_msg = {
            "id": temp_id,
            "fromMe": True,
            "to": chat_id,
            "from": "me",
            "body": text,
            "type": "chat",
            "timestamp": int(time.time()),
            "hasMedia": False,
            "quotedMsg": quoted_copy,
            "hasQuotedMsg": bool(quoted_copy),
            "ack": 0
        }
        self.append_message(optimistic_msg, animate=True)

        from client.thread_utils import safe_start_thread
        sender = MessageSenderThread(chat_id, text, quoted_id)
        sender.sent.connect(lambda real_msg: self._on_message_sent(temp_id, real_msg))
        sender.failed.connect(lambda err: QMessageBox.warning(self.window(), "Send Failed", f"Could not send message:\n{err}"))
        safe_start_thread(sender)

    def _on_message_sent(self, temp_id: str, real_msg: dict):
        if real_msg:
            raw_id = str(real_msg.get("id") or "")
            norm_id = normalize_msg_id(raw_id)
            if "ack" not in real_msg or real_msg.get("ack", 0) < 1:
                real_msg["ack"] = 1

            if temp_id in self.message_bubbles:
                bubble = self.message_bubbles.pop(temp_id)
                bubble.update_message(real_msg)
                if norm_id:
                    self.message_bubbles[norm_id] = bubble
                if raw_id:
                    self.message_bubbles[raw_id] = bubble
            elif norm_id and norm_id in self.message_bubbles:
                self.message_bubbles[norm_id].update_message(real_msg)
            elif raw_id and raw_id in self.message_bubbles:
                self.message_bubbles[raw_id].update_message(real_msg)
            
            self.message_sent.emit(real_msg)

    def _attach_file(self):
        if not self.active_chat:
            return
        top_window = self.window()
        file_path, _ = QFileDialog.getOpenFileName(
            top_window, "Choose File to Send", "",
            "All Supported Files (*.jpg *.jpeg *.png *.webp *.gif *.pdf *.doc *.docx *.mp3 *.ogg *.mp4 *.zip);;All Files (*)"
        )
        if top_window and top_window.isVisible():
            top_window.raise_()
            top_window.activateWindow()

        if not file_path:
            return

        chat_id = self.active_chat.get("id")
        caption = self.input_edit.toPlainText().strip()
        quoted_id = self.reply_to_msg.get("id") if self.reply_to_msg else None
        quoted_copy = dict(self.reply_to_msg) if self.reply_to_msg else None

        self.input_edit.clear()
        self.input_edit._adjust_height()
        self.clear_reply()

        ext = file_path.lower().split(".")[-1]
        msg_type = "image" if ext in ("png", "jpg", "jpeg", "webp", "gif") else "document"

        temp_id = f"sent_{int(time.time() * 1000)}"
        optimistic_msg = {
            "id": temp_id,
            "fromMe": True,
            "to": chat_id,
            "from": "me",
            "body": caption,
            "type": msg_type,
            "timestamp": int(time.time()),
            "hasMedia": True,
            "localFilePath": file_path if msg_type == "image" else None,
            "quotedMsg": quoted_copy,
            "hasQuotedMsg": bool(quoted_copy),
            "ack": 0
        }
        self.append_message(optimistic_msg, animate=True)
        self.loading_bar.setVisible(True)

        from client.thread_utils import safe_start_thread
        sender = MediaSenderThread(chat_id, file_path, caption, quoted_id=quoted_id)
        def _on_attach_ok(real_msg):
            self.loading_bar.setVisible(False)
            self._on_message_sent(temp_id, real_msg)

        def _on_attach_fail(err):
            self.loading_bar.setVisible(False)
            self.update_message_ack(temp_id, -1)
            QMessageBox.warning(self.window(), "Upload Failed", f"Could not send media:\n{err}")

        sender.sent.connect(_on_attach_ok)
        sender.failed.connect(_on_attach_fail)
        safe_start_thread(sender)

    def set_reply_to(self, msg: dict):
        self.reply_to_msg = msg
        sender = "You" if msg.get("fromMe") else sender_label(msg, fallback="Contact")
        body = msg.get("body", "[Media]")
        if len(body) > 40:
            body = body[:40] + "..."
        self.reply_preview_lbl.setText(f"Replying to <b>{sender}</b>: {body}")
        self.reply_banner.setVisible(True)
        self.input_edit.setFocus()

    def clear_reply(self):
        self.reply_to_msg = None
        self.reply_banner.setVisible(False)

    def _on_forward_message(self, msg_data: dict):
        msg_id = msg_data.get("id")
        if not msg_id:
            return
        top_window = self.window()
        from client.widgets.forward_dialog import ForwardMessageDialog
        dlg = ForwardMessageDialog(msg_id, getattr(self, "all_chats", []), parent=top_window)
        dlg.exec()
        if top_window and top_window.isVisible():
            top_window.raise_()
            top_window.activateWindow()

    def _toggle_voice_recording(self):
        if not self.active_chat:
            return
        if self._voice_proc:
            self._cancel_voice_recording()
            return
        self._start_voice_recording()

    def _start_voice_recording(self):
        import subprocess
        import shutil
        import tempfile
        self._voice_secs = 0
        self._voice_file = tempfile.NamedTemporaryFile(delete=False, suffix=".ogg").name

        if shutil.which("ffmpeg"):
            cmd = ["ffmpeg", "-y", "-f", "pulse", "-i", "default", "-c:a", "libopus", self._voice_file]
        elif shutil.which("parecord"):
            cmd = ["parecord", "--file-format=ogg", self._voice_file]
        elif shutil.which("arecord"):
            self._voice_file = tempfile.NamedTemporaryFile(delete=False, suffix=".wav").name
            cmd = ["arecord", "-f", "cd", self._voice_file]
        else:
            QMessageBox.warning(self, "No Recorder", "No audio recording utility (ffmpeg, arecord) found on system.")
            return

        try:
            self._voice_proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._voice_timer.start()
            self.voice_rec_lbl.setText("🔴 0:00")
            self.input_edit.setVisible(False)
            self.voice_rec_frame.setVisible(True)
        except Exception as e:
            QMessageBox.critical(self, "Recording Error", f"Failed to start recording:\n{e}")

    def _update_voice_timer(self):
        self._voice_secs += 1
        mins = self._voice_secs // 60
        secs = self._voice_secs % 60
        self.voice_rec_lbl.setText(f"🔴 {mins}:{secs:02d}")

    def _cancel_voice_recording(self):
        self._voice_timer.stop()
        if self._voice_proc:
            try:
                self._voice_proc.terminate()
                self._voice_proc.wait(timeout=1)
            except Exception:
                try:
                    self._voice_proc.kill()
                except Exception:
                    pass
            self._voice_proc = None
        if self._voice_file and os.path.exists(self._voice_file):
            try:
                os.remove(self._voice_file)
            except Exception:
                pass
        self._voice_file = None
        self.voice_rec_frame.setVisible(False)
        self.input_edit.setVisible(True)

    def _send_voice_recording(self):
        self._voice_timer.stop()
        if self._voice_proc:
            try:
                self._voice_proc.terminate()
                self._voice_proc.wait(timeout=2)
            except Exception:
                try:
                    self._voice_proc.kill()
                except Exception:
                    pass
            self._voice_proc = None

        self.voice_rec_frame.setVisible(False)
        self.input_edit.setVisible(True)

        if not self._voice_file or not os.path.exists(self._voice_file) or os.path.getsize(self._voice_file) < 100:
            return

        if not self.active_chat:
            return

        chat_id = self.active_chat.get("id")
        file_path = self._voice_file
        duration = self._voice_secs
        quoted_id = self.reply_to_msg.get("id") if self.reply_to_msg else None
        self.clear_reply()

        temp_id = f"sent_{int(time.time() * 1000)}"
        optimistic_msg = {
            "id": temp_id,
            "fromMe": True,
            "to": chat_id,
            "from": "me",
            "body": "",
            "type": "ptt",
            "duration": duration,
            "timestamp": int(time.time()),
            "hasMedia": True,
            "ack": 0
        }
        self.append_message(optimistic_msg, animate=True)
        self.loading_bar.setVisible(True)

        from client.thread_utils import safe_start_thread
        sender = MediaSenderThread(chat_id, file_path, caption="", is_audio=True, quoted_id=quoted_id)
        def _on_v_ok(real_msg):
            self.loading_bar.setVisible(False)
            self._on_message_sent(temp_id, real_msg)

        def _on_v_fail(err):
            self.loading_bar.setVisible(False)
            self.update_message_ack(temp_id, -1)
            QMessageBox.warning(self, "Voice Note Failed", f"Could not send voice message:\n{err}")

        sender.sent.connect(_on_v_ok)
        sender.failed.connect(_on_v_fail)
        safe_start_thread(sender)
