import os
import time
from datetime import datetime
import tempfile
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton,
    QFrame, QFileDialog, QMessageBox, QSizePolicy, QMenu, QApplication,
    QGraphicsOpacityEffect, QSlider, QDialog, QScrollArea
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, QPropertyAnimation, QEasingCurve, QSize
from PyQt6.QtGui import QPixmap, QImage, QColor, QFont, QCursor

from client.api import api
from client.icons import get_icon, SVG_PLAY, SVG_PAUSE, SVG_FORWARD, SVG_REPLY
from client.utils import safe_extract_user, person_label, sender_label

class MediaDownloaderThread(QThread):
    media_ready = pyqtSignal(bytes, str) # data, message_id
    media_error = pyqtSignal(str, str) # error, message_id

    def __init__(self, message_id: str, parent=None):
        super().__init__(parent)
        self.message_id = message_id

    def run(self):
        try:
            data = api.download_media(self.message_id)
            self.media_ready.emit(data, self.message_id)
        except Exception as e:
            self.media_error.emit(str(e), self.message_id)

class AudioPlayerWidget(QFrame):
    def __init__(self, msg_id: str, duration=None, parent=None):
        super().__init__(parent)
        self.msg_id = msg_id
        
        # Safely parse duration to integer seconds
        self.duration_secs = 0
        if duration is not None:
            try:
                if isinstance(duration, str):
                    if ":" in duration:
                        parts = duration.strip().split(":")
                        if len(parts) == 2:
                            self.duration_secs = int(float(parts[0])) * 60 + int(float(parts[1]))
                        elif len(parts) == 3:
                            self.duration_secs = int(float(parts[0])) * 3600 + int(float(parts[1])) * 60 + int(float(parts[2]))
                        else:
                            self.duration_secs = int(float(parts[0]))
                    else:
                        self.duration_secs = int(float(duration))
                elif isinstance(duration, (int, float)):
                    self.duration_secs = int(duration)
            except Exception:
                self.duration_secs = 0

        self.temp_audio_file = None
        self.is_downloaded = False
        self.is_loading = False
        self.setFixedWidth(240)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(8)

        self.play_btn = QPushButton()
        self.play_btn.setFixedSize(30, 30)
        self.play_btn.clicked.connect(self._toggle_play)
        layout.addWidget(self.play_btn)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setValue(0)
        self.slider.sliderMoved.connect(self._on_slider_moved)
        layout.addWidget(self.slider, 1)

        dur_text = f"{self.duration_secs // 60}:{self.duration_secs % 60:02d}" if self.duration_secs else "0:00"
        self.time_lbl = QLabel(f"0:00 / {dur_text}")
        layout.addWidget(self.time_lbl)

        # Qt Multimedia player
        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)
        self.audio_output.setVolume(1.0)

        self.player.positionChanged.connect(self._on_position_changed)
        self.player.durationChanged.connect(self._on_duration_changed)
        self.player.playbackStateChanged.connect(self._on_playback_state_changed)

        self.refresh_theme()

    def refresh_theme(self):
        from client.theme import current_theme
        theme = current_theme()
        self.setStyleSheet(f"""
            QFrame {{
                background-color: {theme.bg_card};
                border: 1px solid {theme.border_subtle};
                border-radius: 6px;
            }}
            QSlider::groove:horizontal {{
                height: 4px;
                background: {theme.border};
                border-radius: 2px;
            }}
            QSlider::sub-page:horizontal {{
                background: {theme.accent};
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                background: {theme.accent_text};
                width: 10px;
                margin-top: -3px;
                margin-bottom: -3px;
                border-radius: 5px;
            }}
        """)
        self.play_btn.setIcon(get_icon(SVG_PLAY, theme.accent_text, theme.accent_text, 14))
        self.play_btn.setIconSize(QSize(14, 14))
        self.play_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {theme.accent};
                border-radius: 15px;
                border: none;
            }}
            QPushButton:hover {{
                background-color: {theme.accent_hover};
            }}
        """)
        self.time_lbl.setStyleSheet(f"color: {theme.text_secondary}; font-size: 8pt; min-width: 65px;")

    def _toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
            self.play_btn.setIcon(get_icon(SVG_PLAY, "#ffffff", "#ffffff", 14))
            return

        if not self.is_downloaded:
            if self.is_loading:
                return
            self.is_loading = True
            self.time_lbl.setText("Loading...")
            from client.thread_utils import safe_start_thread
            downloader = MediaDownloaderThread(self.msg_id)
            def _on_ready(data, mid):
                self.is_loading = False
                self.is_downloaded = True
                ext = ".ogg"
                f = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
                f.write(data)
                f.close()
                self.temp_audio_file = f.name
                self.player.setSource(QUrl.fromLocalFile(self.temp_audio_file))
                self.player.play()
                self.play_btn.setIcon(get_icon(SVG_PAUSE, "#ffffff", "#ffffff", 14))
            
            def _on_err(err, mid):
                self.is_loading = False
                self.time_lbl.setText("Failed")
                
            downloader.media_ready.connect(_on_ready)
            downloader.media_error.connect(_on_err)
            safe_start_thread(downloader)
        else:
            self.player.play()
            self.play_btn.setIcon(get_icon(SVG_PAUSE, "#ffffff", "#ffffff", 14))

    def _on_position_changed(self, pos_ms):
        if not self.slider.isSliderDown():
            dur_ms = self.player.duration()
            if dur_ms > 0:
                self.slider.setValue(int(pos_ms * 100 / dur_ms))
            
            curr_s = pos_ms // 1000
            tot_s = max(self.duration_secs, dur_ms // 1000)
            self.time_lbl.setText(f"{curr_s // 60}:{curr_s % 60:02d} / {tot_s // 60}:{tot_s % 60:02d}")

    def _on_duration_changed(self, dur_ms):
        if dur_ms > 0:
            self.duration_secs = dur_ms // 1000

    def _on_slider_moved(self, val):
        dur_ms = self.player.duration()
        if dur_ms > 0:
            target_ms = int(val * dur_ms / 100)
            self.player.setPosition(target_ms)

    def _on_playback_state_changed(self, state):
        if state == QMediaPlayer.PlaybackState.StoppedState:
            self.play_btn.setIcon(get_icon(SVG_PLAY, "#ffffff", "#ffffff", 14))
            self.slider.setValue(0)


class ImageViewerDialog(QDialog):
    def __init__(self, pixmap: QPixmap, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("Photo Preview - WhatsQT")
        self.resize(800, 600)
        self.original_pixmap = pixmap
        self.zoom_factor = 1.0

        from client.theme import current_theme
        theme = current_theme()

        self.setStyleSheet(f"""
            QDialog {{
                background-color: {theme.bg_window};
            }}
            QScrollArea {{
                background-color: {theme.bg_chat};
                border: 1px solid {theme.border};
            }}
            QPushButton {{
                background-color: {theme.bg_card};
                color: {theme.text_primary};
                border: 1px solid {theme.border};
                border-radius: {theme.border_radius};
                padding: 5px 12px;
                font-size: 9pt;
                font-weight: 500;
            }}
            QPushButton:hover {{
                background-color: {theme.bg_item_hover};
                border-color: {theme.accent};
                color: {theme.text_primary};
            }}
            QPushButton:pressed {{
                background-color: {theme.accent};
                color: {theme.accent_text};
            }}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Toolbar
        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)

        btn_zoom_in = QPushButton("Zoom In (+)")
        btn_zoom_in.clicked.connect(self._zoom_in)
        toolbar.addWidget(btn_zoom_in)

        btn_zoom_out = QPushButton("Zoom Out (-)")
        btn_zoom_out.clicked.connect(self._zoom_out)
        toolbar.addWidget(btn_zoom_out)

        btn_fit = QPushButton("100% / Reset")
        btn_fit.clicked.connect(self._reset_zoom)
        toolbar.addWidget(btn_fit)

        toolbar.addStretch()

        btn_copy = QPushButton("Copy Image")
        btn_copy.clicked.connect(self._copy_image)
        toolbar.addWidget(btn_copy)

        btn_save = QPushButton("Save As...")
        btn_save.setObjectName("primaryButton")
        btn_save.setStyleSheet(f"background-color: {theme.accent}; color: {theme.accent_text}; font-weight: bold;")
        btn_save.clicked.connect(self._save_image)
        toolbar.addWidget(btn_save)

        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.close)
        toolbar.addWidget(btn_close)

        layout.addLayout(toolbar)

        # Scroll Area with image
        self.scroll_area = QScrollArea(self)
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll_area.setWidgetResizable(True)

        self.img_container = QWidget()
        self.img_container.setStyleSheet(f"background-color: {theme.bg_chat};")
        img_layout = QVBoxLayout(self.img_container)
        img_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        img_layout.setContentsMargins(0, 0, 0, 0)

        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setPixmap(self.original_pixmap)
        img_layout.addWidget(self.image_label)

        self.scroll_area.setWidget(self.img_container)
        layout.addWidget(self.scroll_area, 1)

    def _zoom_in(self):
        self.zoom_factor = min(self.zoom_factor * 1.25, 4.0)
        self._update_scaled_image()

    def _zoom_out(self):
        self.zoom_factor = max(self.zoom_factor / 1.25, 0.25)
        self._update_scaled_image()

    def _reset_zoom(self):
        self.zoom_factor = 1.0
        self._update_scaled_image()

    def _update_scaled_image(self):
        if self.original_pixmap.isNull():
            return
        if abs(self.zoom_factor - 1.0) < 0.01:
            self.image_label.setPixmap(self.original_pixmap)
            self.image_label.resize(self.original_pixmap.size())
        else:
            w = int(self.original_pixmap.width() * self.zoom_factor)
            h = int(self.original_pixmap.height() * self.zoom_factor)
            scaled = self.original_pixmap.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.image_label.setPixmap(scaled)
            self.image_label.resize(scaled.size())

    def _copy_image(self):
        if not self.original_pixmap.isNull():
            QApplication.clipboard().setPixmap(self.original_pixmap)
            QMessageBox.information(self, "Copied", "Image copied to clipboard!")

    def _save_image(self):
        if self.original_pixmap.isNull():
            return
        save_path, _ = QFileDialog.getSaveFileName(self, "Save Image As", os.path.expanduser("~/photo.png"), "PNG Image (*.png);;JPEG Image (*.jpg *.jpeg);;All Files (*)")
        if save_path:
            self.original_pixmap.save(save_path)
            QMessageBox.information(self, "Saved", f"Image saved successfully to:\n{save_path}")

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        elif event.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self._zoom_in()
        elif event.key() == Qt.Key.Key_Minus:
            self._zoom_out()
        else:
            super().keyPressEvent(event)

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


class MessageBubble(QWidget):
    reply_clicked = pyqtSignal(dict)
    forward_clicked = pyqtSignal(dict)
    delete_requested = pyqtSignal(dict, bool)  # (msg_data, everyone)

    def __init__(self, msg_data: dict, is_group: bool = False, animate: bool = False, parent=None):
        super().__init__(parent)
        self.msg_data = msg_data
        self.is_group = is_group
        self.from_me = msg_data.get("fromMe", False)
        self.media_data = None
        self._downloader = None
        self.audio_player = None
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self._init_ui()
        if animate:
            self._start_animation()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.msg_data.get("type") != "revoked":
                self.reply_clicked.emit(self.msg_data)

    def _start_animation(self):
        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity")
        self._anim.setDuration(160)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.finished.connect(lambda: self.setGraphicsEffect(None))
        self._anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)

    def _show_context_menu(self, pos):
        from client.theme import current_theme
        theme = current_theme()
        menu = QMenu(self)
        menu.setStyleSheet(f"""
            QMenu {{
                background-color: {theme.menu_bg};
                border: 1px solid {theme.border};
                border-radius: {theme.border_radius};
                padding: 4px;
                color: {theme.menu_text};
            }}
            QMenu::item {{
                padding: 6px 16px;
                border-radius: {theme.border_radius};
            }}
            QMenu::item:selected {{
                background-color: {theme.menu_hover_bg};
                color: {theme.menu_hover_text};
            }}
            QMenu::separator {{
                height: 1px;
                background: {theme.border_subtle};
                margin: 4px 6px;
            }}
        """)
        msg_type = self.msg_data.get("type", "chat")
        is_revoked = (msg_type == "revoked")

        if not is_revoked:
            act_reply = menu.addAction("↩ Reply")
            act_reply.triggered.connect(lambda: self.reply_clicked.emit(self.msg_data))

            act_forward = menu.addAction("↪ Forward")
            act_forward.triggered.connect(lambda: self.forward_clicked.emit(self.msg_data))

            menu.addSeparator()

            body = self.msg_data.get("body")
            selected_text = ""
            if hasattr(self, "body_label") and self.body_label:
                selected_text = self.body_label.selectedText().strip()

            if selected_text:
                act_copy_sel = menu.addAction("Copy Selected Text")
                act_copy_sel.triggered.connect(lambda: QApplication.clipboard().setText(selected_text))

            if body:
                act_copy = menu.addAction("Copy Full Message")
                act_copy.triggered.connect(lambda: QApplication.clipboard().setText(body))

            if msg_type == "sticker":
                menu.addSeparator()
                act_star = menu.addAction("⭐ Add to Starred Stickers")
                act_star.triggered.connect(self._star_this_sticker)

            menu.addSeparator()

            delete_menu = menu.addMenu("🗑 Delete message")
            if self.from_me or self.is_group:
                act_del_everyone = delete_menu.addAction("Delete for everyone")
                act_del_everyone.triggered.connect(lambda: self._prompt_delete(everyone=True))

            act_del_me = delete_menu.addAction("Delete for me")
            act_del_me.triggered.connect(lambda: self._prompt_delete(everyone=False))
        else:
            act_del_me = menu.addAction("🗑 Delete for me")
            act_del_me.triggered.connect(lambda: self._prompt_delete(everyone=False))

        menu.exec(self.mapToGlobal(pos))

    def _prompt_delete(self, everyone: bool):
        msg_id = self.msg_data.get("id")
        if not msg_id:
            return

        if everyone:
            title = "Delete for Everyone"
            text = "Are you sure you want to permanently delete this message for everyone in the chat?"
            btn_text = "Delete for Everyone"
        else:
            title = "Delete for Me"
            text = "Delete this message for yourself? It will be removed from your chat on this device."
            btn_text = "Delete for Me"

        msg_box = QMessageBox(self.window())
        msg_box.setWindowTitle(title)
        msg_box.setText(text)
        msg_box.setIcon(QMessageBox.Icon.Question)
        del_btn = msg_box.addButton(btn_text, QMessageBox.ButtonRole.AcceptRole)
        del_btn.setStyleSheet("background-color: #a83232; color: #ffffff; padding: 4px 12px; font-weight: bold; border-radius: 4px;")
        cancel_btn = msg_box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        cancel_btn.setStyleSheet("padding: 4px 12px; border-radius: 4px;")
        msg_box.setDefaultButton(del_btn)
        msg_box.exec()

        if msg_box.clickedButton() == del_btn:
            self.delete_requested.emit(self.msg_data, everyone)

    def mark_as_revoked(self, by_me: bool = False):
        self.msg_data["type"] = "revoked"
        revoked_text = "🚫 You deleted this message" if (by_me or self.from_me) else "🚫 This message was deleted"
        self.msg_data["body"] = revoked_text

        if hasattr(self, "image_label") and self.image_label:
            self.image_label.hide()
        if hasattr(self, "audio_player") and self.audio_player:
            self.audio_player.hide()

        if hasattr(self, "body_label") and self.body_label:
            from client.theme import current_theme
            self.body_label.setText(revoked_text)
            self.body_label.setStyleSheet(f"color: {current_theme().text_muted}; font-style: italic; font-size: 9.5pt;")
            self.body_label.show()

    def _star_this_sticker(self):
        from client.widgets.sticker_picker import save_starred_sticker
        import base64
        msg_id = self.msg_data.get("id")
        base64_str = ""
        if self.media_data:
            base64_str = base64.b64encode(self.media_data).decode("ascii")
        save_starred_sticker({
            "id": msg_id or f"starred_{int(time.time())}",
            "base64Data": base64_str,
            "mimetype": "image/webp",
            "isStarred": True
        })
        from client.thread_utils import run_in_background
        if msg_id:
            run_in_background(lambda: api.star_sticker(msg_id))
        QMessageBox.information(self, "Starred", "Sticker added to your Starred Stickers!")

    def _apply_bubble_style(self):
        from client.theme import current_theme
        theme = current_theme()

        msg_type = self.msg_data.get("type", "chat")
        if msg_type == "sticker" and self.media_data:
            self.bubble_frame.setStyleSheet("background: transparent; border: none;")
        else:
            bg = theme.bubble_outbound_bg if self.from_me else theme.bubble_inbound_bg
            border = theme.bubble_outbound_border if self.from_me else theme.bubble_inbound_border
            if theme.is_cyberpunk:
                # Neon rail on the side the message came from, hard corners elsewhere.
                rail = theme.glow_color if self.from_me else theme.alt_accent
                side = "border-right" if self.from_me else "border-left"
                self.bubble_frame.setStyleSheet(f"""
                    QFrame#messageBubble {{
                        background-color: {bg};
                        border: 1px solid {border};
                        {side}: 3px solid {rail};
                        border-radius: {theme.bubble_corner};
                    }}
                """)
            else:
                self.bubble_frame.setStyleSheet(f"""
                    QFrame#messageBubble {{
                        background-color: {bg};
                        border: 1px solid {border};
                        border-radius: {theme.bubble_corner};
                    }}
                """)

        text_col = theme.bubble_outbound_text if self.from_me else theme.bubble_inbound_text
        if hasattr(self, "body_label") and self.body_label:
            is_revoked = (msg_type == "revoked")
            if is_revoked or msg_type in ("call_log", "gp2"):
                self.body_label.setStyleSheet(f"color: {theme.text_muted}; font-style: italic; font-size: 9.5pt;")
            else:
                self.body_label.setStyleSheet(f"color: {text_col}; font-size: 10pt;")

        if hasattr(self, "ts_label") and self.ts_label:
            self.ts_label.setStyleSheet(f"color: {theme.text_muted}; font-size: 8pt;")

        if hasattr(self, "ack_label") and self.ack_label:
            ack = self.msg_data.get("ack", 0)
            ack_col = theme.alt_accent if ack >= 3 else theme.text_muted
            self.ack_label.setStyleSheet(f"color: {ack_col}; font-size: 9pt;")

        if hasattr(self, "quote_box") and self.quote_box:
            self.quote_box.setStyleSheet(f"""
                QFrame {{
                    background-color: {theme.quote_bg};
                    border-left: 3px solid {theme.quote_bar};
                    border-radius: {theme.bubble_corner};
                    padding: 3px 6px;
                }}
            """)
            if hasattr(self, "quote_sender_lbl") and self.quote_sender_lbl:
                self.quote_sender_lbl.setStyleSheet(f"color: {theme.quote_title}; font-weight: bold; font-size: 8.5pt;")
            if hasattr(self, "quote_body_lbl") and self.quote_body_lbl:
                self.quote_body_lbl.setStyleSheet(f"color: {theme.quote_text}; font-size: 8.5pt;")

        if hasattr(self, "sender_lbl") and self.sender_lbl:
            self.sender_lbl.setStyleSheet(f"color: {theme.accent}; font-weight: bold; font-size: 9pt;")

        if hasattr(self, "audio_player") and self.audio_player:
            self.audio_player.refresh_theme()

    def refresh_theme(self):
        self._apply_bubble_style()

    def _init_ui(self):
        # Outer horizontal layout to align left (incoming) or right (outgoing)
        outer_layout = QHBoxLayout(self)
        outer_layout.setContentsMargins(8, 2, 8, 2)
        outer_layout.setSpacing(0)

        # Message Container Bubble Frame
        self.bubble_frame = QFrame()
        self.bubble_frame.setObjectName("messageBubble")
        self.bubble_frame.setMaximumWidth(500)
        self.bubble_frame.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.bubble_frame.customContextMenuRequested.connect(lambda pos: self._show_context_menu(self.bubble_frame.mapTo(self, pos)))
        self.bubble_frame.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)

        self.bubble_layout = QVBoxLayout(self.bubble_frame)
        self.bubble_layout.setContentsMargins(8, 6, 8, 5)
        self.bubble_layout.setSpacing(4)

        # Group Sender Name (if incoming in a group)
        if self.is_group and not self.from_me:
            sender_name = sender_label(self.msg_data, fallback="Unknown member")
            self.sender_lbl = QLabel(sender_name)
            self.bubble_layout.addWidget(self.sender_lbl)

        # Quoted / Reply Preview
        quoted = self.msg_data.get("quotedMsg") or self.msg_data.get("_quotedMsg")
        if quoted and isinstance(quoted, dict):
            self.quote_box = QFrame()
            quote_layout = QVBoxLayout(self.quote_box)
            quote_layout.setContentsMargins(6, 4, 6, 4)
            quote_layout.setSpacing(2)

            quote_user = "You" if quoted.get("fromMe") else person_label(
                quoted.get("authorName"), quoted.get("from"),
                quoted.get("authorPhone"), fallback="Contact")
            self.quote_sender_lbl = QLabel(quote_user)
            quote_layout.addWidget(self.quote_sender_lbl)

            q_body = quoted.get("body") or quoted.get("caption") or ("[Media]" if quoted.get("hasMedia") else "")
            if not q_body:
                q_body = "[Message]"
            if len(q_body) > 70:
                q_body = q_body[:70] + "..."
            self.quote_body_lbl = QLabel(q_body)
            quote_layout.addWidget(self.quote_body_lbl)

            self.bubble_layout.addWidget(self.quote_box)

        msg_type = self.msg_data.get("type", "chat")
        is_revoked = (msg_type == "revoked")

        # Media Section
        if not is_revoked and self.msg_data.get("hasMedia"):
            self._setup_media_view(self.bubble_layout)

        # Message Text
        body = self.msg_data.get("body", "")
        
        if is_revoked:
            body = "🚫 You deleted this message" if self.from_me else "🚫 This message was deleted"
        elif not body and not self.msg_data.get("hasMedia"):
            if msg_type == "call_log":
                body = "[Voice / Video Call]"
            elif msg_type == "gp2":
                body = "[Group Notification]"

        if body and (msg_type != "image" or not self.msg_data.get("hasMedia") or body or is_revoked):
            self.body_label = QLabel(body)
            self.body_label.setWordWrap(True)
            self.body_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse |
                Qt.TextInteractionFlag.LinksAccessibleByMouse
            )
            self.body_label.setOpenExternalLinks(True)
            self.body_label.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.body_label.customContextMenuRequested.connect(lambda pos: self._show_context_menu(self.body_label.mapTo(self, pos)))
            self.bubble_layout.addWidget(self.body_label)

        # Bottom info row: Timestamp + Status ticks
        info_layout = QHBoxLayout()
        info_layout.setContentsMargins(0, 2, 0, 0)
        info_layout.setSpacing(4)
        info_layout.addStretch()

        ts_text = self._format_timestamp(self.msg_data.get("timestamp"))
        self.ts_label = QLabel(ts_text)
        info_layout.addWidget(self.ts_label)

        if self.from_me:
            self.ack_label = QLabel(self._format_ack(self.msg_data.get("ack", 0)))
            info_layout.addWidget(self.ack_label)

        self.bubble_layout.addLayout(info_layout)
        self._apply_bubble_style()

        # Position alignment
        if self.from_me:
            outer_layout.addStretch(1)
            outer_layout.addWidget(self.bubble_frame)
        else:
            outer_layout.addWidget(self.bubble_frame)
            outer_layout.addStretch(1)

    def update_ack(self, ack: int):
        self.msg_data["ack"] = ack
        if hasattr(self, "ack_label"):
            self.ack_label.setText(self._format_ack(ack))
            from client.theme import current_theme
            theme = current_theme()
            ack_col = "#3584e4" if ack >= 3 else theme.text_muted
            self.ack_label.setStyleSheet(f"color: {ack_col}; font-size: 9pt;")

    def update_message(self, new_data: dict):
        self.msg_data.update(new_data)
        ack = new_data.get("ack", self.msg_data.get("ack", 0))
        self.update_ack(ack)
        if "timestamp" in new_data and hasattr(self, "ts_label"):
            self.ts_label.setText(self._format_timestamp(new_data["timestamp"]))
        
        # If media was not loaded and now we have a real ID
        if self.msg_data.get("hasMedia") and hasattr(self, "image_label") and not self.media_data and not self.msg_data.get("localFilePath"):
            real_id = new_data.get("id")
            if real_id and not str(real_id).startswith("sent_") and not str(real_id).startswith("temp_"):
                self._load_media(real_id)

    def _setup_media_view(self, layout: QVBoxLayout):
        from client.theme import current_theme
        theme = current_theme()
        msg_type = self.msg_data.get("type", "")
        msg_id = self.msg_data.get("id")

        if msg_type in ("image", "sticker"):
            self.image_label = QLabel("Loading image...")
            self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.image_label.setStyleSheet(f"""
                QLabel {{
                    background-color: {theme.bg_card};
                    border: 1px dashed {theme.border};
                    border-radius: {theme.border_radius};
                    padding: 8px;
                    color: {theme.text_muted};
                    min-width: 140px;
                    min-height: 100px;
                    max-width: 280px;
                }}
            """)
            layout.addWidget(self.image_label)

            local_path = self.msg_data.get("localFilePath")
            if local_path and os.path.exists(local_path):
                pix = QPixmap(local_path)
                if not pix.isNull():
                    scaled = pix.scaled(280, 220, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    self.image_label.setPixmap(scaled)
                    self.image_label.setStyleSheet(f"border: 1px solid {theme.border}; border-radius: {theme.border_radius};")
                    self.image_label.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
                    self.image_label.mousePressEvent = lambda e: self._show_full_image(pix)
            elif msg_id and not str(msg_id).startswith("sent_") and not str(msg_id).startswith("temp_"):
                self._load_media(msg_id)

        elif msg_type in ("audio", "ptt"):
            dur = self.msg_data.get("duration") or 0
            self.audio_player = AudioPlayerWidget(msg_id, duration=dur, parent=self)
            layout.addWidget(self.audio_player)

        else: # Generic document / video / file
            doc_box = QFrame()
            doc_box.setStyleSheet(f"background-color: {theme.bg_card}; border: 1px solid {theme.border_subtle}; border-radius: 4px; padding: 4px;")
            d_layout = QHBoxLayout(doc_box)
            d_layout.setContentsMargins(6, 4, 6, 4)
            d_label = QLabel(f"{msg_type.capitalize()} Attachment")
            d_label.setStyleSheet(f"color: {theme.text_primary}; font-size: 9pt;")
            d_layout.addWidget(d_label)

            download_btn = QPushButton("Download")
            download_btn.setObjectName("primaryButton")
            download_btn.setStyleSheet(f"background-color: {theme.accent}; color: {theme.accent_text}; padding: 3px 8px;")
            download_btn.clicked.connect(lambda: self._download_and_save(msg_id))
            d_layout.addWidget(download_btn)
            layout.addWidget(doc_box)

    def _load_media(self, msg_id: str):
        from client.thread_utils import safe_start_thread
        self._downloader = MediaDownloaderThread(msg_id)
        self._downloader.media_ready.connect(self._on_media_downloaded)
        self._downloader.media_error.connect(self._on_media_error)
        safe_start_thread(self._downloader)

    def _on_media_downloaded(self, data: bytes, msg_id: str):
        self.media_data = data
        pix = QPixmap()
        if pix.loadFromData(data):
            msg_type = self.msg_data.get("type", "")
            if msg_type == "sticker":
                scaled = pix.scaled(150, 150, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                if hasattr(self, "image_label"):
                    self.image_label.setPixmap(scaled)
                    self.image_label.setStyleSheet("background: transparent; border: none;")
                    if hasattr(self, "bubble_frame"):
                        self.bubble_frame.setStyleSheet("background: transparent; border: none;")
            else:
                scaled = pix.scaled(280, 220, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                if hasattr(self, "image_label"):
                    self.image_label.setPixmap(scaled)
                    self.image_label.setStyleSheet("border: 1px solid #000000; border-radius: 4px;")
                    self.image_label.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
                    self.image_label.mousePressEvent = lambda e: self._show_full_image(pix)

    def _on_media_error(self, err: str, msg_id: str):
        if hasattr(self, "image_label"):
            self.image_label.setText("Failed to load media")

    def _show_full_image(self, pixmap: QPixmap):
        top_window = self.window()
        dlg = ImageViewerDialog(pixmap, parent=top_window)
        dlg.exec()
        if top_window and top_window.isVisible():
            top_window.raise_()
            top_window.activateWindow()

    def _download_and_save(self, msg_id: str):
        try:
            data = api.download_media(msg_id)
            save_path, _ = QFileDialog.getSaveFileName(self.window(), "Save File", os.path.expanduser("~"))
            if save_path:
                with open(save_path, "wb") as f:
                    f.write(data)
                QMessageBox.information(self.window(), "Saved", f"File saved to:\n{save_path}")
        except Exception as e:
            QMessageBox.critical(self.window(), "Error", f"Failed to download media:\n{e}")

    def _format_timestamp(self, ts) -> str:
        if not ts:
            return ""
        try:
            dt = datetime.fromtimestamp(ts)
            return dt.strftime("%I:%M %p").lstrip("0")
        except Exception:
            return ""

    def _format_ack(self, ack: int) -> str:
        if ack == -1:
            return "!" # Failed
        elif ack == 1:
            return "✓" # Sent
        elif ack == 2:
            return "✓✓" # Received
        elif ack >= 3:
            return "✓✓" # Read
        return "..." # Pending
