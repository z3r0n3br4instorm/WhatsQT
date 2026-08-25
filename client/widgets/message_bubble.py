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

        self.setStyleSheet("""
            QFrame {
                background-color: #14171a;
                border: 1px solid #2d333b;
                border-radius: 6px;
            }
            QSlider::groove:horizontal {
                height: 4px;
                background: #333842;
                border-radius: 2px;
            }
            QSlider::sub-page:horizontal {
                background: #5c4e45;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #ffffff;
                width: 10px;
                margin-top: -3px;
                margin-bottom: -3px;
                border-radius: 5px;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(8)

        self.play_btn = QPushButton()
        self.play_btn.setFixedSize(30, 30)
        self.play_btn.setIcon(get_icon(SVG_PLAY, "#ffffff", "#ffffff", 14))
        self.play_btn.setIconSize(QSize(14, 14))
        self.play_btn.setStyleSheet("""
            QPushButton {
                background-color: #5c4e45;
                border-radius: 15px;
                border: none;
            }
            QPushButton:hover {
                background-color: #6f5f54;
            }
        """)
        self.play_btn.clicked.connect(self._toggle_play)
        layout.addWidget(self.play_btn)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setValue(0)
        self.slider.sliderMoved.connect(self._on_slider_moved)
        layout.addWidget(self.slider, 1)

        dur_text = f"{self.duration_secs // 60}:{self.duration_secs % 60:02d}" if self.duration_secs else "0:00"
        self.time_lbl = QLabel(f"0:00 / {dur_text}")
        self.time_lbl.setStyleSheet("color: #a0a6b0; font-size: 8pt; min-width: 65px;")
        layout.addWidget(self.time_lbl)

        # Qt Multimedia player
        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)
        self.audio_output.setVolume(1.0)

        self.player.positionChanged.connect(self._on_position_changed)
        self.player.durationChanged.connect(self._on_duration_changed)
        self.player.playbackStateChanged.connect(self._on_playback_state_changed)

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

        self.setStyleSheet("""
            QDialog {
                background-color: #121518;
            }
            QScrollArea {
                background-color: #0d0f12;
                border: 1px solid #23272e;
            }
            QPushButton {
                background-color: #1d2024;
                color: #e0e2e8;
                border: 1px solid #333842;
                border-radius: 4px;
                padding: 5px 12px;
                font-size: 9pt;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #2b3038;
                border-color: #5c4e45;
                color: #ffffff;
            }
            QPushButton:pressed {
                background-color: #5c4e45;
            }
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
        btn_save.setStyleSheet("background-color: #5c4e45; color: #ffffff; font-weight: bold;")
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
        self.img_container.setStyleSheet("background-color: #0d0f12;")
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

    def __init__(self, msg_data: dict, is_group: bool = False, animate: bool = False, parent=None):
        super().__init__(parent)
        self.msg_data = msg_data
        self.is_group = is_group
        self.from_me = msg_data.get("fromMe", False)
        self.media_data = None
        self._downloader = None
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self._init_ui()
        if animate:
            self._start_animation()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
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
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: #1a1e24;
                border: 1px solid #333842;
                border-radius: 6px;
                padding: 4px;
                color: #e0e2e8;
            }
            QMenu::item {
                padding: 6px 16px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background-color: #5c4e45;
                color: #ffffff;
            }
            QMenu::separator {
                height: 1px;
                background: #2d333b;
                margin: 4px 6px;
            }
        """)
        msg_type = self.msg_data.get("type", "chat")
        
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

        menu.exec(self.mapToGlobal(pos))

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

        if self.from_me:
            self.bubble_frame.setStyleSheet("""
                QFrame#messageBubble {
                    background-color: #27211e;
                    border: 1px solid #5c4e45;
                    border-radius: 6px;
                }
            """)
        else:
            self.bubble_frame.setStyleSheet("""
                QFrame#messageBubble {
                    background-color: #1d2024;
                    border: 1px solid #2d333b;
                    border-radius: 6px;
                }
            """)

        self.bubble_layout = QVBoxLayout(self.bubble_frame)
        self.bubble_layout.setContentsMargins(8, 6, 8, 5)
        self.bubble_layout.setSpacing(4)

        # Group Sender Name (if incoming in a group)
        if self.is_group and not self.from_me:
            sender_name = sender_label(self.msg_data, fallback="Unknown member")
            sender_lbl = QLabel(sender_name)
            sender_lbl.setStyleSheet("color: #42a5f5; font-weight: bold; font-size: 9pt;")
            self.bubble_layout.addWidget(sender_lbl)

        # Quoted / Reply Preview
        quoted = self.msg_data.get("quotedMsg") or self.msg_data.get("_quotedMsg")
        if quoted and isinstance(quoted, dict):
            quote_box = QFrame()
            quote_box.setStyleSheet("""
                QFrame {
                    background-color: rgba(0, 0, 0, 0.35);
                    border-left: 3px solid #5c4e45;
                    border-radius: 4px;
                    padding: 3px 6px;
                }
            """)
            quote_layout = QVBoxLayout(quote_box)
            quote_layout.setContentsMargins(6, 4, 6, 4)
            quote_layout.setSpacing(2)

            quote_user = "You" if quoted.get("fromMe") else person_label(
                quoted.get("authorName"), quoted.get("from"),
                quoted.get("authorPhone"), fallback="Contact")
            quote_sender_lbl = QLabel(quote_user)
            quote_sender_lbl.setStyleSheet("color: #d4a373; font-weight: bold; font-size: 8.5pt;")
            quote_layout.addWidget(quote_sender_lbl)

            q_body = quoted.get("body") or quoted.get("caption") or ("[Media]" if quoted.get("hasMedia") else "")
            if not q_body:
                q_body = "[Message]"
            if len(q_body) > 70:
                q_body = q_body[:70] + "..."
            quote_body_lbl = QLabel(q_body)
            quote_body_lbl.setStyleSheet("color: #b0b5be; font-size: 8.5pt;")
            quote_layout.addWidget(quote_body_lbl)

            self.bubble_layout.addWidget(quote_box)

        # Media Section
        if self.msg_data.get("hasMedia"):
            self._setup_media_view(self.bubble_layout)

        # Message Text
        body = self.msg_data.get("body", "")
        msg_type = self.msg_data.get("type", "chat")
        
        if not body and not self.msg_data.get("hasMedia"):
            if msg_type == "call_log":
                body = "[Voice / Video Call]"
            elif msg_type == "gp2":
                body = "[Group Notification]"

        if body and (msg_type != "image" or not self.msg_data.get("hasMedia") or body):
            self.body_label = QLabel(body)
            self.body_label.setWordWrap(True)
            self.body_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse |
                Qt.TextInteractionFlag.LinksAccessibleByMouse
            )
            self.body_label.setOpenExternalLinks(True)
            self.body_label.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.body_label.customContextMenuRequested.connect(lambda pos: self._show_context_menu(self.body_label.mapTo(self, pos)))
            if msg_type in ("call_log", "gp2"):
                self.body_label.setStyleSheet("color: #8c929a; font-style: italic; font-size: 9pt;")
            else:
                self.body_label.setStyleSheet("color: #e0e2e8; font-size: 10pt;")
            self.bubble_layout.addWidget(self.body_label)

        # Bottom info row: Timestamp + Status ticks
        info_layout = QHBoxLayout()
        info_layout.setContentsMargins(0, 2, 0, 0)
        info_layout.setSpacing(4)
        info_layout.addStretch()

        ts_text = self._format_timestamp(self.msg_data.get("timestamp"))
        self.ts_label = QLabel(ts_text)
        self.ts_label.setStyleSheet("color: #8c929a; font-size: 8pt;")
        info_layout.addWidget(self.ts_label)

        if self.from_me:
            self.ack_label = QLabel(self._format_ack(self.msg_data.get("ack", 0)))
            ack_style = "font-size: 9pt; "
            if self.msg_data.get("ack", 0) >= 3:
                ack_style += "color: #42a5f5;" # Blue ticks for read
            else:
                ack_style += "color: #8c929a;"
            self.ack_label.setStyleSheet(ack_style)
            info_layout.addWidget(self.ack_label)

        self.bubble_layout.addLayout(info_layout)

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
            ack_style = "font-size: 9pt; "
            if ack >= 3:
                ack_style += "color: #42a5f5;"
            else:
                ack_style += "color: #8c929a;"
            self.ack_label.setStyleSheet(ack_style)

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
        msg_type = self.msg_data.get("type", "")
        msg_id = self.msg_data.get("id")

        if msg_type in ("image", "sticker"):
            self.image_label = QLabel("Loading image...")
            self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.image_label.setStyleSheet("""
                QLabel {
                    background-color: #14171a;
                    border: 1px dashed #333842;
                    border-radius: 4px;
                    padding: 8px;
                    color: #8c929a;
                    min-width: 140px;
                    min-height: 100px;
                    max-width: 280px;
                }
            """)
            layout.addWidget(self.image_label)

            local_path = self.msg_data.get("localFilePath")
            if local_path and os.path.exists(local_path):
                pix = QPixmap(local_path)
                if not pix.isNull():
                    scaled = pix.scaled(280, 220, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    self.image_label.setPixmap(scaled)
                    self.image_label.setStyleSheet("border: 1px solid #000000; border-radius: 4px;")
                    self.image_label.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
                    self.image_label.mousePressEvent = lambda e: self._show_full_image(pix)
            elif msg_id and not str(msg_id).startswith("sent_") and not str(msg_id).startswith("temp_"):
                self._load_media(msg_id)

        elif msg_type in ("audio", "ptt"):
            dur = self.msg_data.get("duration") or 0
            audio_player = AudioPlayerWidget(msg_id, duration=dur, parent=self)
            layout.addWidget(audio_player)

        else: # Generic document / video / file
            doc_box = QFrame()
            doc_box.setStyleSheet("background-color: #14171a; border-radius: 4px; padding: 4px;")
            d_layout = QHBoxLayout(doc_box)
            d_layout.setContentsMargins(6, 4, 6, 4)
            d_label = QLabel(f"{msg_type.capitalize()} Attachment")
            d_label.setStyleSheet("color: #e0e2e8; font-size: 9pt;")
            d_layout.addWidget(d_label)

            download_btn = QPushButton("Download")
            download_btn.setStyleSheet("background-color: #5c4e45; color: #ffffff; padding: 3px 8px;")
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
