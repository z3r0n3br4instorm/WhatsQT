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
from PyQt6.QtGui import QAction, QActionGroup, QIcon, QFont, QColor

from client.config import config
from client.theme import apply_theme, current_theme, apply_caps_font, THEME_GROUPS
from client.api import api
from client.widgets.chat_item import ChatItemWidget
from client.widgets.chat_view import ChatView
from client.widgets.qr_view import QRView
from client.widgets.settings_dialog import SettingsDialog
from client.widgets.auto_reply_dialog import AutoReplyDialog
from client.widgets.reply_countdown import ReplyCountdown
from client.auto_reply import engine as auto_reply_engine
from client.utils import safe_extract_user, clean_name, display_name, sender_label, is_chat_muted, format_mute_expiration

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
        self._refresh_chrome_font()

        # Restore saved window geometry if available
        saved_geom = config.get_window_geometry()
        if saved_geom:
            self.restoreGeometry(saved_geom)

        # Auto connect on start if configured
        if config.auto_connect:
            self._start_connection()

    def _init_ui(self):
        theme = current_theme()
        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        central_widget = QWidget()
        central_widget.setLayout(main_layout)
        self.setCentralWidget(central_widget)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(1)

        # LEFT PANE: Sidebar
        self.sidebar_widget = QWidget()
        self.sidebar_widget.setObjectName("sidebarWidget")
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
        self.sidebar_loading_bar.setObjectName("sidebarLoadingBar")
        self.sidebar_loading_bar.setFixedHeight(2)
        self.sidebar_loading_bar.setTextVisible(False)
        self.sidebar_loading_bar.setRange(0, 0)
        self.sidebar_loading_bar.setVisible(True)
        sidebar_layout.addWidget(self.sidebar_loading_bar)

        # Chat List Widget
        self.chat_list = QListWidget()
        self.chat_list.setObjectName("chatList")
        self.chat_list.itemClicked.connect(self._on_chat_selected)
        self.chat_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.chat_list.customContextMenuRequested.connect(self._show_chat_context_menu)
        sidebar_layout.addWidget(self.chat_list)

        self.splitter.addWidget(self.sidebar_widget)

        # RIGHT PANE: Stacked Widget (Welcome / QR / Active Chat)
        self.stacked_widget = QStackedWidget()

        # Page 0: Welcome / Empty State
        self.welcome_page = QWidget()
        self.welcome_page.setObjectName("welcomePage")
        w_layout = QVBoxLayout(self.welcome_page)
        w_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        w_layout.setSpacing(10)

        self.welcome_title = QLabel("WhatsQT")
        self.welcome_title.setStyleSheet(f"font-size: 22pt; font-weight: bold; color: {theme.accent};")
        apply_caps_font(self.welcome_title, point_size=22, spacing=3.0)
        w_layout.addWidget(self.welcome_title, alignment=Qt.AlignmentFlag.AlignCenter)

        self.welcome_sub = QLabel("Native Lightweight Qt Client for WhatsApp")
        self.welcome_sub.setStyleSheet(f"color: {theme.text_secondary}; font-size: 11pt;")
        w_layout.addWidget(self.welcome_sub, alignment=Qt.AlignmentFlag.AlignCenter)

        self.welcome_status = QLabel("Connecting and synchronizing WhatsApp...")
        self.welcome_status.setStyleSheet(f"color: {theme.text_muted}; font-size: 9.5pt;")
        w_layout.addWidget(self.welcome_status, alignment=Qt.AlignmentFlag.AlignCenter)

        self.init_progress_bar = QProgressBar()
        self.init_progress_bar.setObjectName("welcomeProgressBar")
        self.init_progress_bar.setFixedWidth(260)
        self.init_progress_bar.setFixedHeight(4)
        self.init_progress_bar.setTextVisible(False)
        self.init_progress_bar.setRange(0, 0)
        w_layout.addWidget(self.init_progress_bar, alignment=Qt.AlignmentFlag.AlignCenter)

        w_btn_row = QHBoxLayout()
        w_btn_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        btn_conn = QPushButton("Configure Server")
        btn_conn.setObjectName("primaryButton")
        btn_conn.clicked.connect(self._open_settings)
        w_btn_row.addWidget(btn_conn)
        w_layout.addLayout(w_btn_row)

        self.stacked_widget.addWidget(self.welcome_page)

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

        self.auto_reply_label = QLabel("")
        self.auto_reply_label.setToolTip("Auto Reply Mode - double-click to configure")
        self.auto_reply_label.setStyleSheet("color: #919191; padding-right: 12px;")
        self.auto_reply_label.mouseDoubleClickEvent = lambda e: self._open_auto_reply()
        self.status_bar.addPermanentWidget(self.auto_reply_label)

        self.host_info_label = QLabel(f"Host: {config.host_url}")
        self.host_info_label.setStyleSheet("color: #919191; padding-right: 10px;")
        self.status_bar.addPermanentWidget(self.host_info_label)

        self._refresh_auto_reply_status()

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

        chats_menu.addSeparator()

        self.mute_menu = chats_menu.addMenu("&Mute Active Chat")
        act_mute_8h = QAction("For 8 Hours", self)
        act_mute_8h.triggered.connect(lambda: self._mute_active_chat(8 * 3600))
        self.mute_menu.addAction(act_mute_8h)

        act_mute_1w = QAction("For 1 Week", self)
        act_mute_1w.triggered.connect(lambda: self._mute_active_chat(7 * 24 * 3600))
        self.mute_menu.addAction(act_mute_1w)

        act_mute_always = QAction("Always", self)
        act_mute_always.triggered.connect(lambda: self._mute_active_chat(None))
        self.mute_menu.addAction(act_mute_always)

        self.act_unmute_current = QAction("&Unmute Active Chat", self)
        self.act_unmute_current.triggered.connect(self._unmute_active_chat)
        chats_menu.addAction(self.act_unmute_current)

        # Tools Menu
        tools_menu = menubar.addMenu("&Tools")

        act_auto_reply = QAction("Auto &Reply Mode...", self)
        act_auto_reply.setShortcut("Ctrl+R")
        act_auto_reply.setToolTip("Automatically answer selected chats in your own style using agy")
        act_auto_reply.triggered.connect(self._open_auto_reply)
        tools_menu.addAction(act_auto_reply)

        self.act_auto_reply_toggle = QAction("Auto Reply &Enabled", self)
        self.act_auto_reply_toggle.setCheckable(True)
        self.act_auto_reply_toggle.setChecked(config.auto_reply_enabled)
        self.act_auto_reply_toggle.toggled.connect(self._toggle_auto_reply)
        tools_menu.addAction(self.act_auto_reply_toggle)

        # View Menu
        view_menu = menubar.addMenu("&View")
        theme_menu = view_menu.addMenu("&Theme")
        self.theme_action_group = QActionGroup(self)
        self.theme_action_group.setExclusive(True)
        self.theme_actions = {}

        curr_theme = config.theme
        # One submenu per family, otherwise the list is far too long to scan.
        for group_name, entries in THEME_GROUPS:
            target = theme_menu if len(THEME_GROUPS) == 1 else theme_menu.addMenu(group_name)
            for theme_id, theme_name in entries:
                act = QAction(theme_name, self)
                act.setCheckable(True)
                if theme_id == curr_theme:
                    act.setChecked(True)
                act.triggered.connect(lambda checked, tid=theme_id: self._set_theme(tid))
                self.theme_action_group.addAction(act)
                target.addAction(act)
                self.theme_actions[theme_id] = act

        # Help Menu
        help_menu = menubar.addMenu("&Help")
        act_about = QAction("&About WhatsQT", self)
        act_about.triggered.connect(self._show_about)
        help_menu.addAction(act_about)

    def _init_tray(self):
        from client.icons import get_icon, SVG_SEND
        theme = current_theme()
        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(get_icon(SVG_SEND, theme.accent, theme.accent, 24))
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
        api.message_deleted.connect(self._on_message_deleted)
        api.message_revoked.connect(self._on_message_revoked)
        api.chat_mute_changed.connect(self._on_chat_mute_changed)
        config.config_changed.connect(self._on_config_changed)

        self.auto_reply_engine = auto_reply_engine
        self.auto_reply_engine.activity.connect(self._on_auto_reply_activity)
        self.auto_reply_engine.busy_changed.connect(lambda _n: self._refresh_auto_reply_status())
        self.auto_reply_engine.countdown_started.connect(self._on_reply_countdown_started)
        self.auto_reply_engine.countdown_tick.connect(self._on_reply_countdown_tick)
        self.auto_reply_engine.countdown_ended.connect(self._on_reply_countdown_ended)

    def _on_config_changed(self, key: str, value: object):
        if key == "host_url":
            self.host_info_label.setText(f"Host: {value}")
        elif key.startswith("auto_reply_"):
            self._refresh_auto_reply_status()

    # ------------------------------------------------------------------
    # Auto Reply Mode
    # ------------------------------------------------------------------

    def _open_auto_reply(self):
        dlg = AutoReplyDialog(self.auto_reply_engine, self.chats_data, self)
        dlg.exec()
        if hasattr(self, "act_auto_reply_toggle"):
            self.act_auto_reply_toggle.blockSignals(True)
            self.act_auto_reply_toggle.setChecked(config.auto_reply_enabled)
            self.act_auto_reply_toggle.blockSignals(False)
        self._refresh_auto_reply_status()

    # -- countdown panel for the rolling batch window ------------------

    def _reply_countdown(self, create: bool = True):
        panel = getattr(self, "_reply_countdown_panel", None)
        if panel is None and create:
            panel = ReplyCountdown(self)
            self._reply_countdown_panel = panel
        return panel

    def _on_reply_countdown_started(self, chat_id: str, chat_name: str, total_ms: int):
        if not config.auto_reply_show_countdown:
            return
        self._reply_countdown().start(chat_id, chat_name, total_ms)

    def _on_reply_countdown_tick(self, chat_id: str, remaining_ms: int):
        panel = self._reply_countdown(create=False)
        if panel is not None:
            panel.tick(chat_id, remaining_ms)

    def _on_reply_countdown_ended(self, chat_id: str):
        panel = self._reply_countdown(create=False)
        if panel is not None:
            panel.end(chat_id)

    def _toggle_auto_reply(self, enabled: bool):
        if enabled:
            problem = self.auto_reply_engine.readiness_problem()
            if problem:
                self.act_auto_reply_toggle.blockSignals(True)
                self.act_auto_reply_toggle.setChecked(False)
                self.act_auto_reply_toggle.blockSignals(False)
                QMessageBox.information(
                    self, "Auto Reply Mode",
                    f"Auto Reply Mode is not configured yet:\n\n{problem}\n\n"
                    "Opening the configuration dialog."
                )
                self._open_auto_reply()
                return
        config.auto_reply_enabled = enabled
        if not enabled:
            self.auto_reply_engine.cancel_pending("auto reply switched off")
        self._refresh_auto_reply_status()

    def _refresh_auto_reply_status(self):
        if not hasattr(self, "auto_reply_label"):
            return
        engine = getattr(self, "auto_reply_engine", auto_reply_engine)
        text = engine.status_text()
        if config.auto_reply_enabled:
            problem = engine.readiness_problem()
            colour = "#ff9800" if problem else "#4caf50"
            if problem:
                text = f"Auto Reply: needs setup"
            self.auto_reply_label.setStyleSheet(
                f"color: {colour}; font-weight: bold; padding-right: 12px;"
            )
            self.auto_reply_label.setToolTip(problem or engine.status_text())
        else:
            self.auto_reply_label.setStyleSheet("color: #919191; padding-right: 12px;")
            self.auto_reply_label.setToolTip("Auto Reply Mode - double-click to configure")
        self.auto_reply_label.setText(text)

    def _on_auto_reply_activity(self, level: str, text: str):
        print(f"[AutoReply/{level}] {text}")
        if level in ("ok", "error"):
            self.status_bar.showMessage(f"Auto Reply: {text}", 6000)
        self._refresh_auto_reply_status()

    def _set_theme(self, theme_name: str):
        config.theme = theme_name
        apply_theme(QApplication.instance(), theme_name)
        if hasattr(self, "theme_actions") and theme_name in self.theme_actions:
            self.theme_actions[theme_name].setChecked(True)

        theme = current_theme()

        # Update tray icon
        if hasattr(self, "tray_icon") and self.tray_icon:
            from client.icons import get_icon, SVG_SEND
            self.tray_icon.setIcon(get_icon(SVG_SEND, theme.accent, theme.accent, 24))

        # Refresh all chat items in list
        for _, widget, _ in self.chat_items_map.values():
            if hasattr(widget, "refresh_theme"):
                widget.refresh_theme()

        # Refresh chat view
        if hasattr(self, "chat_view") and hasattr(self.chat_view, "refresh_theme"):
            self.chat_view.refresh_theme()

        # Refresh welcome page
        if hasattr(self, "welcome_title"):
            self.welcome_title.setStyleSheet(f"font-size: 22pt; font-weight: bold; color: {theme.accent};")
            apply_caps_font(self.welcome_title, point_size=22, spacing=3.0)
        if hasattr(self, "welcome_sub"):
            self.welcome_sub.setStyleSheet(f"color: {theme.text_secondary}; font-size: 11pt;")
        if hasattr(self, "welcome_status"):
            self.welcome_status.setStyleSheet(f"color: {theme.text_muted}; font-size: 9.5pt;")

        self._refresh_chrome_font()

    def _refresh_chrome_font(self):
        """Menu bar and status bar pick up the HUD lettering on cyberpunk skins."""
        menubar = self.menuBar()
        if menubar:
            apply_caps_font(menubar, point_size=9, spacing=2.0)
        if hasattr(self, "status_bar") and self.status_bar:
            apply_caps_font(self.status_bar, point_size=8.5, bold=False, spacing=1.5)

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
            self.chat_list.clear()
            self.chat_items_map.clear()
            self.stacked_widget.setCurrentWidget(self.qr_view)
            from client.thread_utils import run_in_background
            run_in_background(api.request_logout)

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
            user = data.get("user", {}) or {}
            self.auto_reply_engine.set_identity(user)
            user_name = user.get("pushname") or user.get("wid", {}).get("user", "User")
            self.status_label.setText(f"Online: {user_name}")
            self.status_label.setStyleSheet("color: #4caf50; font-weight: bold; padding-left: 6px;")
            self._load_chats()

    def _on_qr_received(self, qr_raw: str, qr_data_url: str):
        self.qr_view.set_qr_data(qr_raw, qr_data_url)
        self.stacked_widget.setCurrentWidget(self.qr_view)

    def _on_ready(self, user_info: dict):
        self.auto_reply_engine.set_identity(user_info or {})
        user_name = user_info.get("pushname") or user_info.get("wid", {}).get("user", "WhatsApp User")
        self.status_label.setText(f"Online: {user_name}")
        self.status_label.setStyleSheet("color: #4caf50; font-weight: bold; padding-left: 6px;")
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
        # Filter out status@broadcast and broadcast channels from chat list
        valid_chats = [
            c for c in chats
            if c.get("id") and c.get("id") != "status@broadcast" and not c.get("id", "").endswith("@broadcast") and not c.get("isStatus")
        ]
        self.chats_data = valid_chats
        self.chat_view.all_chats = valid_chats
        self.auto_reply_engine.set_chats(valid_chats)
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
            if not chat_id or chat_id == "status@broadcast" or chat_id.endswith("@broadcast") or chat.get("isStatus"):
                continue

            # Match on the displayed label and the raw id, so searching by
            # number still works for contacts with no saved name.
            if query:
                haystack = f"{display_name(chat)} {chat_id}".lower()
                if query not in haystack:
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
        if not chat_id or chat_id == "status@broadcast" or chat_id.endswith("@broadcast") or msg.get("isStatus"):
            return
        import time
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

        found_chat = None
        for chat in self.chats_data:
            cid = chat.get("id")
            if cid == chat_id or (cid and chat_id and (cid.split("@")[0] == chat_id.split("@")[0])):
                chat["lastMessage"] = last_msg_summary
                chat["timestamp"] = int(msg_ts)
                # Adopt the sender's pushname when we have nothing better saved.
                author = clean_name(msg.get("authorName"))
                current = clean_name(chat.get("name"))
                if author and (not current or current == safe_extract_user(cid)):
                    chat["name"] = author
                if not msg.get("fromMe"):
                    is_active = (self.chat_view and self.chat_view.active_chat and self.chat_view.active_chat.get("id") == cid)
                    if not is_active:
                        chat["unreadCount"] = chat.get("unreadCount", 0) + 1
                found_chat = chat
                break

        if not found_chat:
            found_chat = {
                "id": chat_id,
                "name": clean_name(msg.get("authorName")),
                "isGroup": chat_id.endswith("@g.us"),
                "unreadCount": 0 if msg.get("fromMe") else 1,
                "timestamp": int(msg_ts),
                "pinned": False,
                "archived": False,
                "lastMessage": last_msg_summary
            }
            self.chats_data.insert(0, found_chat)
            self.auto_reply_engine.set_chats(self.chats_data)

        # Sort chats_data in memory
        self.chats_data.sort(key=self._get_chat_sort_key, reverse=True)

        target_cid = found_chat.get("id")
        # In-place UI update without full list destruction
        if target_cid in self.chat_items_map:
            item, widget, _ = self.chat_items_map[target_cid]
            widget.update_data(found_chat)
            self.chat_items_map[target_cid] = (item, widget, found_chat)
            
            # Reorder item in QListWidget to its new position smoothly
            current_row = self.chat_list.row(item)
            target_row = 0
            if not found_chat.get("pinned"):
                for r in range(self.chat_list.count()):
                    list_item = self.chat_list.item(r)
                    if list_item:
                        cid = list_item.data(Qt.ItemDataRole.UserRole)
                        if cid and cid in self.chat_items_map and self.chat_items_map[cid][2].get("pinned"):
                            target_row = r + 1

            if current_row != target_row and current_row >= 0:
                is_selected = (self.chat_list.currentItem() == item)
                self.chat_list.setUpdatesEnabled(False)
                # takeItem() destroys the row's item widget, so the old widget
                # must never be reinstalled: the view would keep a dangling
                # pointer and crash in updateEditorGeometries() on the next
                # layout pass. Build a fresh row instead.
                taken = self.chat_list.takeItem(current_row) or item
                self.chat_list.insertItem(target_row, taken)
                widget = ChatItemWidget(found_chat)
                self.chat_list.setItemWidget(taken, widget)
                self.chat_items_map[target_cid] = (taken, widget, found_chat)
                if is_selected:
                    self.chat_list.setCurrentItem(taken)
                self.chat_list.setUpdatesEnabled(True)
        else:
            query = self.search_edit.text().strip().lower()
            haystack = f"{display_name(found_chat)} {target_cid}".lower()
            matches_search = not query or query in haystack
            matches_filter = (
                self.active_filter == "all" or
                (self.active_filter == "unread" and found_chat.get("unreadCount", 0) > 0) or
                (self.active_filter == "groups" and found_chat.get("isGroup", False))
            )
            if matches_search and matches_filter:
                item = QListWidgetItem()
                item.setSizeHint(QSize(280, 56))
                item.setData(Qt.ItemDataRole.UserRole, target_cid)
                widget = ChatItemWidget(found_chat)
                target_row = 0
                self.chat_list.insertItem(target_row, item)
                self.chat_list.setItemWidget(item, widget)
                self.chat_items_map[target_cid] = (item, widget, found_chat)

    def _on_message_received(self, msg: dict):
        if msg.get("isStatus") or msg.get("from") == "status@broadcast" or msg.get("to") == "status@broadcast":
            return
        chat_id = msg.get("from")
        if msg.get("fromMe"):
            chat_id = msg.get("to")

        if not chat_id or chat_id == "status@broadcast" or chat_id.endswith("@broadcast"):
            return

        # Update active chat view if open
        if self.stacked_widget.currentWidget() == self.chat_view and self.chat_view.active_chat:
            active_id = self.chat_view.active_chat.get("id")
            if active_id and (active_id == chat_id or active_id.split("@")[0] == str(chat_id).split("@")[0]):
                self.chat_view.append_message(msg)

        # Check if incoming chat is muted
        is_muted = False
        for chat in self.chats_data:
            cid = chat.get("id")
            if cid == chat_id or (cid and chat_id and cid.split("@")[0] == str(chat_id).split("@")[0]):
                is_muted = is_chat_muted(chat)
                break

        # Show desktop notification & sound only if notifications enabled and NOT muted
        if config.enable_notifications and not msg.get("fromMe") and not is_muted:
            body = msg.get("body") or f"[{msg.get('type', 'Media')}]"
            sender = sender_label(msg)
            self._send_desktop_notification(f"Message from {sender}", body)
            self._play_notification_sound()

        # Update and re-sort chat list instantly
        self._update_chat_with_message(chat_id, msg)

        # Hand the message to Auto Reply Mode (it decides whether to answer)
        try:
            self.auto_reply_engine.handle_message(msg)
        except Exception as e:
            print(f"[AutoReply] dispatch failed: {e}")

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

    def _on_message_ack(self, data: dict):
        # Update checkmark / ack in active chat view
        msg_id = data.get("id")
        ack = data.get("ack", 0)
        if msg_id and self.chat_view:
            self.chat_view.update_message_ack(msg_id, ack)

    def _on_message_deleted(self, data: dict):
        msg_id = data.get("messageId") or data.get("id")
        everyone = bool(data.get("everyone", False))

        if not msg_id:
            return

        # 1. Update active chat view if open
        if self.chat_view and self.chat_view.active_chat:
            self.chat_view.update_message_deleted(msg_id, everyone=everyone, by_me=False)

        # 2. Update sidebar chat item if lastMessage was this message
        for chat in self.chats_data:
            last_msg = chat.get("lastMessage")
            if last_msg:
                last_id = str(last_msg.get("id") or "")
                if last_id == msg_id or (last_id and msg_id and last_id.split("_")[-1] == msg_id.split("_")[-1]):
                    if everyone:
                        last_msg["type"] = "revoked"
                        last_msg["body"] = "🚫 This message was deleted"
                    else:
                        last_msg["body"] = "[Message deleted]"
                    cid = chat.get("id")
                    if cid in self.chat_items_map:
                        item, widget, _ = self.chat_items_map[cid]
                        widget.update_data(chat)
                        self.chat_items_map[cid] = (item, widget, chat)
                    break

    def _on_message_revoked(self, data: dict):
        msg_id = data.get("id")
        if msg_id:
            self._on_message_deleted({"messageId": msg_id, "chatId": data.get("chatId"), "everyone": True})

    def _sync_contact_pictures(self):
        from client.widgets.chat_item import clear_avatar_cache
        clear_avatar_cache()
        api.clear_avatar_cache()
        for chat_id, (item, widget, chat) in self.chat_items_map.items():
            widget.avatar.pixmap = None
            widget.avatar.load_avatar(chat_id, force_reload=True)
        if self.chat_view and self.chat_view.active_chat:
            cid = self.chat_view.active_chat.get("id")
            if cid:
                self.chat_view.avatar.pixmap = None
                self.chat_view.avatar.load_avatar(cid, force_reload=True)
        self.status_bar.showMessage("Synchronizing contact pictures...", 3000)

    def _show_chat_context_menu(self, pos):
        item = self.chat_list.itemAt(pos)
        if not item:
            return
        chat_id = item.data(Qt.ItemDataRole.UserRole)
        if not chat_id:
            return

        chat_data = None
        if chat_id in self.chat_items_map:
            _, _, chat_data = self.chat_items_map[chat_id]
        else:
            for c in self.chats_data:
                if c.get("id") == chat_id:
                    chat_data = c
                    break

        if not chat_data:
            return

        menu = QMenu(self)
        muted = is_chat_muted(chat_data)

        from client.icons import get_icon, SVG_BELL, SVG_BELL_OFF

        if muted:
            act_unmute = QAction(get_icon(SVG_BELL, "#4caf50", "#81c784", 16), "Unmute notifications", self)
            act_unmute.triggered.connect(lambda: self._unmute_chat(chat_id))
            menu.addAction(act_unmute)
        else:
            mute_menu = menu.addMenu(get_icon(SVG_BELL_OFF, "#e0e2e8", "#ffffff", 16), "Mute notifications")

            act_8h = QAction("For 8 Hours", self)
            act_8h.triggered.connect(lambda: self._mute_chat(chat_id, duration=8 * 3600))
            mute_menu.addAction(act_8h)

            act_1w = QAction("For 1 Week", self)
            act_1w.triggered.connect(lambda: self._mute_chat(chat_id, duration=7 * 24 * 3600))
            mute_menu.addAction(act_1w)

            act_always = QAction("Always", self)
            act_always.triggered.connect(lambda: self._mute_chat(chat_id, duration=None))
            mute_menu.addAction(act_always)

        menu.addSeparator()

        # Mark as read (if unread > 0)
        unread = chat_data.get("unreadCount", 0)
        if unread > 0:
            act_mark_read = QAction("Mark as read", self)
            act_mark_read.triggered.connect(lambda: self._mark_chat_read(chat_id))
            menu.addAction(act_mark_read)

        # Copy contact phone / ID
        phone = chat_data.get("phoneNumber") or safe_extract_user(chat_id)
        if phone:
            act_copy_phone = QAction("Copy phone number", self)
            act_copy_phone.triggered.connect(lambda: QApplication.clipboard().setText(phone))
            menu.addAction(act_copy_phone)

        act_copy_id = QAction("Copy chat ID", self)
        act_copy_id.triggered.connect(lambda: QApplication.clipboard().setText(chat_id))
        menu.addAction(act_copy_id)

        menu.exec(self.chat_list.mapToGlobal(pos))

    def _mark_chat_read(self, chat_id: str):
        if not chat_id:
            return
        api.mark_seen(chat_id)
        for chat in self.chats_data:
            if chat.get("id") == chat_id:
                chat["unreadCount"] = 0
                if chat_id in self.chat_items_map:
                    item, widget, _ = self.chat_items_map[chat_id]
                    widget.update_data(chat)
                    self.chat_items_map[chat_id] = (item, widget, chat)
                break

    def _mute_active_chat(self, duration: int = None):
        if self.chat_view and self.chat_view.active_chat:
            cid = self.chat_view.active_chat.get("id")
            if cid:
                self._mute_chat(cid, duration)

    def _unmute_active_chat(self):
        if self.chat_view and self.chat_view.active_chat:
            cid = self.chat_view.active_chat.get("id")
            if cid:
                self._unmute_chat(cid)

    def _mute_chat(self, chat_id: str, duration: int = None):
        if not chat_id:
            return
        from client.thread_utils import run_in_background
        def _task():
            try:
                api.mute_chat(chat_id, duration=duration)
            except Exception as e:
                print(f"[WhatsQT] Failed to mute chat {chat_id}:", e)
        run_in_background(_task)

        import time
        exp = (int(time.time()) + duration) if duration else -1
        self._apply_mute_change_to_chat(chat_id, is_muted=True, mute_expiration=exp)
        self.status_bar.showMessage("Chat muted", 3000)

    def _unmute_chat(self, chat_id: str):
        if not chat_id:
            return
        from client.thread_utils import run_in_background
        def _task():
            try:
                api.unmute_chat(chat_id)
            except Exception as e:
                print(f"[WhatsQT] Failed to unmute chat {chat_id}:", e)
        run_in_background(_task)

        self._apply_mute_change_to_chat(chat_id, is_muted=False, mute_expiration=0)
        self.status_bar.showMessage("Chat unmuted", 3000)

    def _apply_mute_change_to_chat(self, chat_id: str, is_muted: bool, mute_expiration: int):
        for chat in self.chats_data:
            cid = chat.get("id")
            if cid == chat_id or (cid and chat_id and cid.split("@")[0] == chat_id.split("@")[0]):
                chat["isMuted"] = is_muted
                chat["muteExpiration"] = mute_expiration
                if cid in self.chat_items_map:
                    item, widget, _ = self.chat_items_map[cid]
                    widget.update_data(chat)
                    self.chat_items_map[cid] = (item, widget, chat)
                break
        if self.chat_view and self.chat_view.active_chat:
            acid = self.chat_view.active_chat.get("id")
            if acid == chat_id or (acid and chat_id and acid.split("@")[0] == chat_id.split("@")[0]):
                self.chat_view.update_mute_state(is_muted, mute_expiration)

    def _on_chat_mute_changed(self, data: dict):
        chat_id = data.get("chatId")
        is_muted = bool(data.get("isMuted"))
        mute_exp = data.get("muteExpiration", 0)
        if chat_id:
            self._apply_mute_change_to_chat(chat_id, is_muted, mute_exp)

    def _show_about(self):
        QMessageBox.about(
            self, "About WhatsQT",
            "<h3>WhatsQT 1.0</h3>"
            "<p>A native, ultra-lightweight WhatsApp client built with <b>Qt</b> and <b>whatsapp-web.js</b>.</p>"
            "<p>Styled to match classic Openbox / GTK desktop themes with minimal resource footprint, "
            "plus editor palettes (Catppuccin, Tokyo Night, Gruvbox, Rosé Pine, Nord and friends) "
            "and neon cyberpunk skins that reshape the interface itself.</p>"
        )

    def closeEvent(self, event):
        # Save geometry
        config.save_window_geometry(self.saveGeometry())
        config.save_splitter_state(self.splitter.saveState())
        self.auto_reply_engine.shutdown()
        panel = self._reply_countdown(create=False)
        if panel is not None:
            panel.clear()
        api.stop()
        event.accept()
        QApplication.instance().quit()
