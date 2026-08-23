"""
Settings Dialog for WhatsQT.
Allows configuring persistent HostIP/URL, Auth Token, Theme, and preferences.
"""

import time
import requests
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QCheckBox, QGroupBox, QMessageBox
)
from PyQt6.QtCore import Qt
from client.config import config
from client.theme import apply_theme

class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("WhatsQT Settings")
        self.resize(480, 420)
        self._init_ui()
        self._load_values()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(14)
        main_layout.setContentsMargins(18, 18, 18, 18)

        # Server Configuration Group
        server_group = QGroupBox("Server Connection (HostIP & Port)")
        server_group.setStyleSheet("QGroupBox { font-weight: bold; border: 1px solid #333842; margin-top: 6px; padding-top: 10px; }")
        s_layout = QVBoxLayout(server_group)
        s_layout.setSpacing(10)

        # Host URL / IP
        lbl_host = QLabel("Server Host URL / IP:")
        lbl_host.setStyleSheet("color: #e0e2e8;")
        s_layout.addWidget(lbl_host)

        self.host_input = QLineEdit()
        self.host_input.setPlaceholderText("http://localhost:3000 or http://192.168.1.100:3000")
        s_layout.addWidget(self.host_input)

        # Auth Token
        lbl_token = QLabel("Auth Token (Optional - if server is password protected):")
        lbl_token.setStyleSheet("color: #e0e2e8;")
        s_layout.addWidget(lbl_token)

        self.token_input = QLineEdit()
        self.token_input.setPlaceholderText("Leave blank if no token is configured")
        self.token_input.setEchoMode(QLineEdit.EchoMode.Password)
        s_layout.addWidget(self.token_input)

        # Test Connection button & status label
        test_row = QHBoxLayout()
        self.test_btn = QPushButton("Test Connection")
        self.test_btn.clicked.connect(self._test_connection)
        test_row.addWidget(self.test_btn)

        self.test_status_lbl = QLabel("")
        self.test_status_lbl.setStyleSheet("font-size: 9pt;")
        test_row.addWidget(self.test_status_lbl)
        test_row.addStretch()

        s_layout.addLayout(test_row)
        main_layout.addWidget(server_group)

        # Appearance & Behavior Group
        app_group = QGroupBox("Appearance & Preferences")
        app_group.setStyleSheet("QGroupBox { font-weight: bold; border: 1px solid #333842; margin-top: 6px; padding-top: 10px; }")
        a_layout = QVBoxLayout(app_group)
        a_layout.setSpacing(10)

        # Theme selector
        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel("Theme:"))
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Natura Dark (Matches Openbox/GTK)", "natura_dark")
        self.theme_combo.addItem("Natura Light", "natura_light")
        self.theme_combo.addItem("Classic System Theme", "system")
        theme_row.addWidget(self.theme_combo)
        a_layout.addLayout(theme_row)

        # Auto Connect checkbox
        self.auto_connect_cb = QCheckBox("Automatically connect on application startup")
        a_layout.addWidget(self.auto_connect_cb)

        # Notifications checkbox
        self.notifications_cb = QCheckBox("Enable desktop notifications for incoming messages")
        a_layout.addWidget(self.notifications_cb)

        main_layout.addWidget(app_group)

        # Dialog Buttons (Save / Cancel)
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.cancel_btn)

        self.save_btn = QPushButton("Save Settings")
        self.save_btn.setObjectName("primaryButton")
        self.save_btn.clicked.connect(self._save_settings)
        btn_row.addWidget(self.save_btn)

        main_layout.addLayout(btn_row)

    def _load_values(self):
        self.host_input.setText(config.host_url)
        self.token_input.setText(config.auth_token)

        current_theme = config.theme
        idx = self.theme_combo.findData(current_theme)
        if idx >= 0:
            self.theme_combo.setCurrentIndex(idx)

        self.auto_connect_cb.setChecked(config.auto_connect)
        self.notifications_cb.setChecked(config.enable_notifications)

    def _test_connection(self):
        host = self.host_input.text().strip()
        if host.endswith("/"):
            host = host[:-1]
        if not host.startswith("http://") and not host.startswith("https://"):
            host = "http://" + host

        token = self.token_input.text().strip()
        headers = {}
        if token:
            headers["x-auth-token"] = token

        self.test_status_lbl.setText("Testing connection...")
        self.test_status_lbl.setStyleSheet("color: #42a5f5;")
        self.repaint()

        try:
            start_t = time.time()
            res = requests.get(f"{host}/api/status", headers=headers, timeout=5)
            elapsed_ms = int((time.time() - start_t) * 1000)

            if res.status_code == 200:
                data = res.json()
                state = data.get("state", "UNKNOWN")
                self.test_status_lbl.setText(f"Connected ({elapsed_ms}ms, State: {state})")
                self.test_status_lbl.setStyleSheet("color: #4caf50; font-weight: bold;")
            elif res.status_code == 401:
                self.test_status_lbl.setText("Unauthorized: Invalid Auth Token")
                self.test_status_lbl.setStyleSheet("color: #ef5350; font-weight: bold;")
            else:
                self.test_status_lbl.setText(f"Server Error: HTTP {res.status_code}")
                self.test_status_lbl.setStyleSheet("color: #ef5350; font-weight: bold;")
        except Exception as e:
            self.test_status_lbl.setText(f"Connection Failed: {str(e)[:30]}...")
            self.test_status_lbl.setStyleSheet("color: #ef5350; font-weight: bold;")

    def _save_settings(self):
        host = self.host_input.text().strip()
        if not host:
            QMessageBox.warning(self, "Invalid Host", "Please enter a valid Host URL or IP address.")
            return

        config.host_url = host
        config.auth_token = self.token_input.text().strip()
        config.theme = self.theme_combo.currentData()
        config.auto_connect = self.auto_connect_cb.isChecked()
        config.enable_notifications = self.notifications_cb.isChecked()

        # Apply theme
        from PyQt6.QtWidgets import QApplication
        apply_theme(QApplication.instance(), config.theme)

        self.accept()
