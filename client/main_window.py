"""
Main Window for WhatsQT.
Classic Desktop Openbox-styled WhatsApp client with native Qt widgets, persistent storage, and real-time syncing.
"""

import sys
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QSplitter,
    QLineEdit, QListWidget, QListWidgetItem, QStackedWidget,
    QStatusBar, QMenuBar, QMenu, QMessageBox, QLabel, QPushButton,
    QSystemTrayIcon, QApplication, QFrame
)
from PyQt6.QtCore import Qt, QSize, QThread, pyqtSignal
from PyQt6.QtGui import QAction, QIcon, QFont, QColor

from client.config import config
from client.theme import apply_theme
from client.api import api
from client.widgets.chat_item import ChatItemWidget
from client.widgets.chat_view import ChatView
from client.widgets.qr_view import QRView
from client.widgets.settings_dialog import SettingsDialog
from client.widgets.message_bubble import safe_extract_user

class ChatListLoaderThread(QThread):
    chats_loaded = pyqtSignal(list)
    error_occurred = pyqtSignal(str)

    def run(self):
        try:
            chats = api.get_chats()
            self.chats_loaded.emit(chats)
        except Exception as e:
            self.error_occurred.emit(str(e))


class WhatsQTMainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("WhatsQT")
        self.resize(1000, 680)

        self.chats_data = []
        self.chat_items_map = {} # chat_id -> (QListWidgetItem, ChatItemWidget)
        self.active_filter = "all" # 'all', 'unread', 'groups'
        self._chat_loader = None

        self._init_ui()
        self._init_menu()
        self._init_tray()
        self._connect_signals()

        # Restore saved window geometry if available
        saved_geom = config.get_window_geometry()
        if saved_geom:
            self.restoreGeometry(saved_geom)

        # Auto connect on start if configured
        if config.auto_connect:
            self._start_connection()

    def _init_ui(self):
        central_widget = QWidget(self)
        central_widget.setObjectName("centralWidget")
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Main horizontal splitter
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(1)

        # LEFT PANE: Sidebar
        self.sidebar_widget = QWidget()
        self.sidebar_widget.setStyleSheet("background-color: #1d2024; border-right: 1px solid #000000;")
        sidebar_layout = QVBoxLayout(self.sidebar_widget)
        sidebar_layout.setContentsMargins(8, 8, 8, 8)
        sidebar_layout.setSpacing(8)

        # Search Bar
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search chats...")
        self.search_edit.textChanged.connect(self._on_search_text_changed)
        sidebar_layout.addWidget(self.search_edit)

        # Filter Tabs Row (All, Unread, Groups)
        filter_row = QHBoxLayout()
        filter_row.setSpacing(4)

        self.btn_filter_all = QPushButton("All")
        self.btn_filter_all.setObjectName("filterBtnActive")
        self.btn_filter_all.clicked.connect(lambda: self._set_filter("all"))
        filter_row.addWidget(self.btn_filter_all)

        self.btn_filter_unread = QPushButton("Unread")
        self.btn_filter_unread.setObjectName("filterBtn")
        self.btn_filter_unread.clicked.connect(lambda: self._set_filter("unread"))
        filter_row.addWidget(self.btn_filter_unread)

        self.btn_filter_groups = QPushButton("Groups")
        self.btn_filter_groups.setObjectName("filterBtn")
        self.btn_filter_groups.clicked.connect(lambda: self._set_filter("groups"))
        filter_row.addWidget(self.btn_filter_groups)

        sidebar_layout.addLayout(filter_row)

        # Sidebar Loading Bar
        from PyQt6.QtWidgets import QProgressBar
        self.sidebar_loading_bar = QProgressBar()
        self.sidebar_loading_bar.setFixedHeight(2)
        self.sidebar_loading_bar.setTextVisible(False)
        self.sidebar_loading_bar.setRange(0, 0)
        self.sidebar_loading_bar.setVisible(True)
        self.sidebar_loading_bar.setStyleSheet("""
            QProgressBar {
                background-color: #16191d;
                border: none;
                height: 2px;
            }
            QProgressBar::chunk {
                background-color: #5c4e45;
            }
        """)
        sidebar_layout.addWidget(self.sidebar_loading_bar)

        # Chat List Widget
        self.chat_list = QListWidget()
        self.chat_list.setStyleSheet("""
            QListWidget {
                background-color: #1d2024;
                border: 1px solid #333842;
                border-radius: 4px;
                outline: none;
            }
            QListWidget::item {
                border-bottom: 1px solid #25292e;
                padding: 0px;
            }
            QListWidget::item:hover {
                background-color: #282c32;
            }
            QListWidget::item:selected {
                background-color: #363d47;
                border-left: 3px solid #5c4e45;
            }
        """)
        self.chat_list.itemClicked.connect(self._on_chat_selected)
        sidebar_layout.addWidget(self.chat_list)

        self.splitter.addWidget(self.sidebar_widget)

        # RIGHT PANE: Stacked Widget (Welcome / QR / Active Chat)
        self.stacked_widget = QStackedWidget()

        # Page 0: Welcome / Empty State
        welcome_page = QWidget()
        welcome_page.setStyleSheet("background-color: #101418;")
        w_layout = QVBoxLayout(welcome_page)
        w_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        w_layout.setSpacing(10)

        welcome_title = QLabel("WhatsQT")
        welcome_title.setStyleSheet("font-size: 22pt; font-weight: bold; color: #5c4e45;")
        w_layout.addWidget(welcome_title, alignment=Qt.AlignmentFlag.AlignCenter)

        welcome_sub = QLabel("Native Lightweight Qt Client for WhatsApp")
        welcome_sub.setStyleSheet("color: #8c929a; font-size: 11pt;")
        w_layout.addWidget(welcome_sub, alignment=Qt.AlignmentFlag.AlignCenter)

        self.welcome_status = QLabel("Connecting and synchronizing WhatsApp...")
        self.welcome_status.setStyleSheet("color: #a0a6b0; font-size: 9.5pt;")
        w_layout.addWidget(self.welcome_status, alignment=Qt.AlignmentFlag.AlignCenter)

        self.init_progress_bar = QProgressBar()
        self.init_progress_bar.setFixedWidth(260)
        self.init_progress_bar.setFixedHeight(4)
        self.init_progress_bar.setTextVisible(False)
        self.init_progress_bar.setRange(0, 0)
        self.init_progress_bar.setStyleSheet("""
            QProgressBar {
                background-color: #1d2024;
                border: 1px solid #333842;
                border-radius: 2px;
            }
            QProgressBar::chunk {
                background-color: #5c4e45;
                border-radius: 2px;
            }
        """)
        w_layout.addWidget(self.init_progress_bar, alignment=Qt.AlignmentFlag.AlignCenter)

        w_btn_row = QHBoxLayout()
        w_btn_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        btn_conn = QPushButton("Configure Server")
        btn_conn.setObjectName("primaryButton")
        btn_conn.clicked.connect(self._open_settings)
        w_btn_row.addWidget(btn_conn)
        w_layout.addLayout(w_btn_row)

        self.stacked_widget.addWidget(welcome_page)

        # Page 1: QR Code View
        self.qr_view = QRView()
        self.stacked_widget.addWidget(self.qr_view)

        # Page 2: Active Chat View
        self.chat_view = ChatView()
        self.chat_view.message_sent.connect(self._on_own_message_sent)
        self.stacked_widget.addWidget(self.chat_view)

        self.splitter.addWidget(self.stacked_widget)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)

        # Set initial splitter ratio (330px sidebar, remainder right)
        self.sidebar_widget.setMinimumWidth(280)
        self.sidebar_widget.setMaximumWidth(480)
        self.splitter.setSizes([330, 670])
        main_layout.addWidget(self.splitter)

        # Status Bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_label = QLabel("Offline")
        self.status_label.setStyleSheet("color: #ef5350; font-weight: bold; padding-left: 6px;")
        self.status_bar.addWidget(self.status_label)

        self.host_info_label = QLabel(f"Host: {config.host_url}")
        self.host_info_label.setStyleSheet("color: #919191; padding-right: 10px;")
        self.status_bar.addPermanentWidget(self.host_info_label)

    def _init_menu(self):
        menubar = self.menuBar()

        # File Menu
        file_menu = menubar.addMenu("&File")

        act_connect = QAction("&Connect Server", self)
        act_connect.triggered.connect(self._start_connection)
        file_menu.addAction(act_connect)

        act_disconnect = QAction("&Disconnect", self)
        act_disconnect.triggered.connect(self._stop_connection)
        file_menu.addAction(act_disconnect)

        file_menu.addSeparator()

        act_settings = QAction("&Settings...", self)
        act_settings.setShortcut("Ctrl+S")
        act_settings.triggered.connect(self._open_settings)
        file_menu.addAction(act_settings)

        act_qr = QAction("Show &QR Link Screen", self)
        act_qr.triggered.connect(lambda: self.stacked_widget.setCurrentWidget(self.qr_view))
        file_menu.addAction(act_qr)

        file_menu.addSeparator()

        act_logout = QAction("&Logout WhatsApp Session", self)
        act_logout.triggered.connect(self._logout_session)
        file_menu.addAction(act_logout)

        act_quit = QAction("&Quit", self)
        act_quit.setShortcut("Ctrl+Q")
        act_quit.triggered.connect(self.close)
        file_menu.addAction(act_quit)

        # Chats Menu
        chats_menu = menubar.addMenu("&Chats")

        act_refresh = QAction("&Refresh Chat List", self)
        act_refresh.setShortcut("F5")
        act_refresh.triggered.connect(self._load_chats)
        chats_menu.addAction(act_refresh)

        act_sync_pics = QAction("&Sync Contact Pictures", self)
        act_sync_pics.setToolTip("Manually synchronize and refresh contact and group profile pictures")
        act_sync_pics.triggered.connect(self._sync_contact_pictures)
        chats_menu.addAction(act_sync_pics)

        # View Menu
        view_menu = menubar.addMenu("&View")

        act_theme_dark = QAction("Natura Dark Theme", self)
        act_theme_dark.triggered.connect(lambda: self._set_theme("natura_dark"))
        view_menu.addAction(act_theme_dark)

        act_theme_light = QAction("Natura Light Theme", self)
        act_theme_light.triggered.connect(lambda: self._set_theme("natura_light"))
        view_menu.addAction(act_theme_light)

        act_theme_sys = QAction("System Classic Theme", self)
        act_theme_sys.triggered.connect(lambda: self._set_theme("system"))
        view_menu.addAction(act_theme_sys)

        # Help Menu
        help_menu = menubar.addMenu("&Help")
        act_about = QAction("&About WhatsQT", self)
        act_about.triggered.connect(self._show_about)
        help_menu.addAction(act_about)

    def _init_tray(self):
        from client.icons import get_icon, SVG_SEND
        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(get_icon(SVG_SEND, "#5c4e45", "#5c4e45", 24))
        self.tray_icon.setToolTip("WhatsQT")
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.isVisible():
                self.hide()
            else:
                self.showNormal()
                self.activateWindow()

    def _connect_signals(self):
        api.connected.connect(self._on_ws_connected)
        api.disconnected.connect(self._on_ws_disconnected)
        api.status_changed.connect(self._on_status_changed)
        api.qr_received.connect(self._on_qr_received)
        api.ready.connect(self._on_ready)
        api.message_received.connect(self._on_message_received)
        api.message_ack.connect(self._on_message_ack)
        config.config_changed.connect(self._on_config_changed)

    def _on_config_changed(self, key: str, value: object):
        if key == "host_url":
            self.host_info_label.setText(f"Host: {value}")

    def _set_theme(self, theme_name: str):
        config.theme = theme_name
        apply_theme(QApplication.instance(), theme_name)

    def _open_settings(self):
        dlg = SettingsDialog(self)
        if dlg.exec():
            # Restart connection with new settings
            self._start_connection()

    def _start_connection(self):
        self.status_label.setText("Connecting...")
        self.status_label.setStyleSheet("color: #42a5f5; font-weight: bold; padding-left: 6px;")
        api.start()

    def _stop_connection(self):
        api.stop()
        self.status_label.setText("Offline")
        self.status_label.setStyleSheet("color: #ef5350; font-weight: bold; padding-left: 6px;")

    def _logout_session(self):
        reply = QMessageBox.question(
            self, "Logout Confirmation",
            "Are you sure you want to log out of WhatsApp?\nYou will need to scan the QR code again.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            try:
                api.request_logout()
                self.chat_list.clear()
                self.chat_items_map.clear()
                self.stacked_widget.setCurrentWidget(self.qr_view)
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to logout:\n{e}")

    def _on_ws_connected(self):
        self.status_label.setText("Server Connected")
        self.status_label.setStyleSheet("color: #4caf50; font-weight: bold; padding-left: 6px;")

    def _on_ws_disconnected(self, reason: str):
        self.status_label.setText(f"Disconnected ({reason[:20]})")
        self.status_label.setStyleSheet("color: #ef5350; font-weight: bold; padding-left: 6px;")

    def _on_status_changed(self, state: str, data: dict):
        if state == "QR_READY":
            self.status_label.setText("Scan QR Code")
            self.status_label.setStyleSheet("color: #ff9800; font-weight: bold; padding-left: 6px;")
            qr_raw = data.get("qrRaw", "")
            qr_data_url = data.get("qrDataUrl", "")
            if qr_raw or qr_data_url:
                self.qr_view.set_qr_data(qr_raw, qr_data_url)
            self.stacked_widget.setCurrentWidget(self.qr_view)
        elif state == "AUTHENTICATED":
            self.status_label.setText("Authenticated, syncing...")
            self.status_label.setStyleSheet("color: #42a5f5; font-weight: bold; padding-left: 6px;")
        elif state == "READY":
            user = data.get("user", {})
            user_name = user.get("pushname") or user.get("wid", {}).get("user", "User")
            self.status_label.setText(f"Online: {user_name}")
            self.status_label.setStyleSheet("color: #4caf50; font-weight: bold; padding-left: 6px;")
            self._load_chats()

    def _on_qr_received(self, qr_raw: str, qr_data_url: str):
        self.qr_view.set_qr_data(qr_raw, qr_data_url)
        self.stacked_widget.setCurrentWidget(self.qr_view)

    def _on_ready(self, user_info: dict):
        user_name = user_info.get("pushname") or user_info.get("wid", {}).get("user", "WhatsApp User")
        self.status_label.setText(f"Online: {user_name}")
        self.status_label.setStyleSheet("color: #4caf50; font-weight: bold; padding-left: 6px;")
        self._load_chats()
        self._load_chats()

    def _load_chats(self):
        if hasattr(self, "sidebar_loading_bar"):
            self.sidebar_loading_bar.setVisible(True)
        if self._chat_loader and self._chat_loader.isRunning():
            return
        from client.thread_utils import safe_start_thread
        self._chat_loader = ChatListLoaderThread()
        self._chat_loader.chats_loaded.connect(self._on_chats_loaded)
        self._chat_loader.error_occurred.connect(self._on_chats_error)
        safe_start_thread(self._chat_loader)

    def _on_chats_error(self, err: str):
        if hasattr(self, "sidebar_loading_bar"):
            self.sidebar_loading_bar.setVisible(False)
        print(f"[WhatsQT] Failed to fetch chats: {err}")

    def _on_chats_loaded(self, chats: list):
        if hasattr(self, "sidebar_loading_bar"):
            self.sidebar_loading_bar.setVisible(False)
        if hasattr(self, "init_progress_bar"):
            self.init_progress_bar.setVisible(False)
        if hasattr(self, "welcome_status"):
            self.welcome_status.setText("Ready. Select a conversation to start messaging.")
        self.chats_data = chats
        self.chat_view.all_chats = chats
        self._render_chat_list()

    def _get_chat_sort_key(self, chat: dict):
        is_pinned = 1 if chat.get("pinned") else 0
        ts = chat.get("timestamp") or 0
        if isinstance(ts, str):
            try:
                ts = float(ts)
            except Exception:
                ts = 0
        if ts > 10000000000:
            ts = ts / 1000.0

        last_msg = chat.get("lastMessage")
        if last_msg and isinstance(last_msg, dict):
            msg_ts = last_msg.get("timestamp") or 0
            if isinstance(msg_ts, str):
                try:
                    msg_ts = float(msg_ts)
                except Exception:
                    msg_ts = 0
            if msg_ts > 10000000000:
                msg_ts = msg_ts / 1000.0
            if msg_ts > ts:
                ts = msg_ts

        return (is_pinned, ts)

    def _render_chat_list(self):
        query = self.search_edit.text().strip().lower()

        # Sort chats: Pinned first, then newest timestamp descending
        self.chats_data.sort(key=self._get_chat_sort_key, reverse=True)

        # Filter for query and category
        visible_chats = []
        for chat in self.chats_data:
            chat_id = chat.get("id")
            if not chat_id:
                continue

            name = chat.get("name", "")
            if query and query not in name.lower():
                continue

            if self.active_filter == "unread" and chat.get("unreadCount", 0) == 0:
                continue
            if self.active_filter == "groups" and not chat.get("isGroup", False):
                continue

            visible_chats.append(chat)

        self.chat_list.setUpdatesEnabled(False)
        selected_cid = None
        current_item = self.chat_list.currentItem()
        if current_item:
            selected_cid = current_item.data(Qt.ItemDataRole.UserRole)

        self.chat_list.clear()
        self.chat_items_map.clear()

        for chat in visible_chats:
            chat_id = chat.get("id")
            item = QListWidgetItem(self.chat_list)
            item.setSizeHint(QSize(280, 56))
            item.setData(Qt.ItemDataRole.UserRole, chat_id)
            widget = ChatItemWidget(chat)
            self.chat_list.setItemWidget(item, widget)
            self.chat_items_map[chat_id] = (item, widget, chat)
            if selected_cid and chat_id == selected_cid:
                self.chat_list.setCurrentItem(item)

        self.chat_list.setUpdatesEnabled(True)

    def _on_search_text_changed(self, text: str):
        self._render_chat_list()

    def _set_filter(self, filter_name: str):
        self.active_filter = filter_name
        self.btn_filter_all.setObjectName("filterBtnActive" if filter_name == "all" else "filterBtn")
        self.btn_filter_unread.setObjectName("filterBtnActive" if filter_name == "unread" else "filterBtn")
        self.btn_filter_groups.setObjectName("filterBtnActive" if filter_name == "groups" else "filterBtn")

        for btn in (self.btn_filter_all, self.btn_filter_unread, self.btn_filter_groups):
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        self._render_chat_list()

    def _on_chat_selected(self, item: QListWidgetItem):
        chat_id = item.data(Qt.ItemDataRole.UserRole)
        if chat_id in self.chat_items_map:
            _, _, chat_data = self.chat_items_map[chat_id]
            chat_data["unreadCount"] = 0
            self.chat_items_map[chat_id][1].update_data(chat_data)

            self.chat_view.load_chat(chat_data)
            self.stacked_widget.setCurrentWidget(self.chat_view)

    def _update_chat_with_message(self, chat_id: str, msg: dict):
        if not chat_id:
            return
        msg_ts = msg.get("timestamp") or int(time.time())
        if isinstance(msg_ts, str):
            try:
                msg_ts = float(msg_ts)
            except Exception:
                msg_ts = time.time()
        if msg_ts > 10000000000:
            msg_ts = msg_ts / 1000.0

        last_msg_summary = {
            "id": msg.get("id"),
            "body": msg.get("body") or msg.get("caption") or "",
            "type": msg.get("type", "chat"),
            "timestamp": int(msg_ts),
            "fromMe": bool(msg.get("fromMe")),
            "ack": msg.get("ack", 0)
        }

        found = False
        for chat in self.chats_data:
            cid = chat.get("id")
            if cid == chat_id or (cid and chat_id and (cid.split("@")[0] == chat_id.split("@")[0])):
                chat["lastMessage"] = last_msg_summary
                chat["timestamp"] = int(msg_ts)
                if not msg.get("fromMe"):
                    is_active = (self.chat_view and self.chat_view.active_chat and self.chat_view.active_chat.get("id") == cid)
                    if not is_active:
                        chat["unreadCount"] = chat.get("unreadCount", 0) + 1
                found = True
                break

        if not found:
            new_chat = {
                "id": chat_id,
                "name": msg.get("authorName") or safe_extract_user(chat_id) or "Contact",
                "isGroup": chat_id.endswith("@g.us"),
                "unreadCount": 0 if msg.get("fromMe") else 1,
                "timestamp": int(msg_ts),
                "pinned": False,
                "archived": False,
                "lastMessage": last_msg_summary
            }
            self.chats_data.insert(0, new_chat)

        self._render_chat_list()

    def _on_message_received(self, msg: dict):
        chat_id = msg.get("from")
        if msg.get("fromMe"):
            chat_id = msg.get("to")

        # Update active chat view if open
        if self.stacked_widget.currentWidget() == self.chat_view and self.chat_view.active_chat:
            active_id = self.chat_view.active_chat.get("id")
            if active_id and (active_id == chat_id or active_id.split("@")[0] == str(chat_id).split("@")[0]):
                self.chat_view.append_message(msg)

        # Show desktop notification & sound
        if config.enable_notifications and not msg.get("fromMe"):
            body = msg.get("body") or f"[{msg.get('type', 'Media')}]"
            sender = msg.get("authorName") or safe_extract_user(msg.get("from"))
            self._send_desktop_notification(f"Message from {sender}", body)
            self._play_notification_sound()

        # Update and re-sort chat list instantly
        self._update_chat_with_message(chat_id, msg)

    def _on_own_message_sent(self, msg: dict):
        chat_id = msg.get("to") or (self.chat_view.active_chat.get("id") if self.chat_view.active_chat else None)
        if chat_id:
            self._update_chat_with_message(chat_id, msg)

    def _send_desktop_notification(self, title: str, body: str):
        import subprocess, shutil, os
        # 1. Direct FreeDesktop notify-send (connects directly to Dunst / LXDE daemon with dark styling & icon)
        if shutil.which("notify-send"):
            try:
                icon_path = os.path.abspath("assets/whatsqt.png")
                cmd = ["notify-send", "-a", "WhatsQT", "-i", icon_path, title, body]
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            except Exception:
                pass

        # 2. Fallback to Qt Tray showMessage
        if hasattr(self, "tray_icon") and self.tray_icon:
            self.tray_icon.showMessage(title, body, QSystemTrayIcon.MessageIcon.Information, 4000)

    def _play_notification_sound(self):
        import subprocess, shutil, os
        # 1. Try native freedesktop / libcanberra sound event
        if shutil.which("canberra-gtk-play"):
            try:
                subprocess.Popen(["canberra-gtk-play", "-i", "message"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            except Exception:
                pass
        
        # 2. Try standard system sound files with available player
        candidates = [
            "/usr/share/sounds/freedesktop/stereo/message.oga",
            "/usr/share/sounds/freedesktop/stereo/message-new-instant.oga",
            "/usr/share/sounds/gnome/default/alerts/glass.ogg",
            "/usr/share/sounds/freedesktop/stereo/bell.oga"
        ]
        for sound_path in candidates:
            if os.path.exists(sound_path):
                for player in ["paplay", "pw-play", "aplay", "ffplay"]:
                    if shutil.which(player):
                        try:
                            args = [player, sound_path]
                            if player == "ffplay":
                                args = ["ffplay", "-nodisp", "-autoexit", sound_path]
                            subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                            return
                        except Exception:
                            pass
        # 3. Fallback Qt beep
        QApplication.beep()

    def _on_own_message_sent(self, msg: dict):
        self._load_chats()

    def _on_message_ack(self, data: dict):
        # Update checkmark / ack in active chat view
        msg_id = data.get("id")
        ack = data.get("ack", 0)
        if msg_id and self.chat_view:
            self.chat_view.update_message_ack(msg_id, ack)

    def _sync_contact_pictures(self):
        from client.widgets.chat_item import clear_avatar_cache
        clear_avatar_cache()
        for chat_id, (item, widget, chat) in self.chat_items_map.items():
            widget.avatar.pixmap = None
            widget.avatar.load_avatar(chat_id, force_reload=True)
        if self.chat_view and self.chat_view.active_chat:
            cid = self.chat_view.active_chat.get("id")
            if cid:
                self.chat_view.avatar.pixmap = None
                self.chat_view.avatar.load_avatar(cid, force_reload=True)
        self.status_bar.showMessage("Synchronizing contact pictures...", 3000)

    def _show_about(self):
        QMessageBox.about(
            self, "About WhatsQT",
            "<h3>WhatsQT 1.0</h3>"
            "<p>A native, ultra-lightweight WhatsApp client built with <b>Qt</b> and <b>whatsapp-web.js</b>.</p>"
            "<p>Styled to match classic Openbox / GTK desktop themes with minimal resource footprint.</p>"
        )

    def closeEvent(self, event):
        # Save geometry
        config.save_window_geometry(self.saveGeometry())
        config.save_splitter_state(self.splitter.saveState())
        api.stop()
        event.accept()
