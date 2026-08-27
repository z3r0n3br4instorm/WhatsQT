"""
Forward Message Dialog for WhatsQT.
Allows searching and picking a destination chat to forward any message.
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QLabel, QMessageBox
)
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QIcon

from client.api import api
from client.utils import display_name

class ForwardMessageDialog(QDialog):
    def __init__(self, message_id: str, chats: list, parent=None):
        super().__init__(parent)
        self.message_id = message_id
        self.chats = chats or []
        self.selected_chat_id = None
        from client.theme import current_theme
        theme = current_theme()

        self.setWindowTitle("Forward Message")
        self.setFixedSize(380, 460)
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {theme.bg_window};
                border: 1px solid {theme.border};
                border-radius: {theme.border_radius};
            }}
            QLineEdit {{
                background-color: {theme.bg_input};
                color: {theme.text_primary};
                border: 1px solid {theme.border};
                border-radius: {theme.border_radius};
                padding: 6px 10px;
                font-size: 9.5pt;
            }}
            QLineEdit:focus {{
                border-color: {theme.accent};
            }}
            QListWidget {{
                background-color: {theme.bg_input};
                border: 1px solid {theme.border};
                border-radius: {theme.border_radius};
                color: {theme.text_primary};
            }}
            QListWidget::item {{
                padding: 8px;
                border-bottom: 1px solid {theme.border_subtle};
            }}
            QListWidget::item:selected {{
                background-color: {theme.accent};
                color: {theme.accent_text};
            }}
            QListWidget::item:hover {{
                background-color: {theme.bg_item_hover};
            }}
        """)
        self._init_ui()

    def _init_ui(self):
        from client.theme import current_theme
        theme = current_theme()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        title = QLabel("Forward Message To:")
        title.setStyleSheet(f"font-weight: bold; font-size: 11pt; color: {theme.text_primary};")
        layout.addWidget(title)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search contacts or groups...")
        self.search_edit.textChanged.connect(self._filter_chats)
        layout.addWidget(self.search_edit)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._on_forward)
        layout.addWidget(self.list_widget)

        self._populate_list(self.chats)

        btn_box = QHBoxLayout()
        btn_box.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_box.addWidget(cancel_btn)

        self.forward_btn = QPushButton("Forward")
        self.forward_btn.setObjectName("primaryButton")
        self.forward_btn.setStyleSheet(f"background-color: {theme.accent}; color: {theme.accent_text}; font-weight: bold; padding: 6px 16px;")
        self.forward_btn.clicked.connect(self._on_forward)
        btn_box.addWidget(self.forward_btn)

        layout.addLayout(btn_box)

    def _populate_list(self, chats: list):
        self.list_widget.clear()
        for c in chats:
            name = display_name(c)
            is_group = c.get("isGroup", False)
            item = QListWidgetItem(f"{'[Group] ' if is_group else ''}{name}")
            item.setData(Qt.ItemDataRole.UserRole, c.get("id"))
            item.setToolTip(str(c.get("id") or ""))
            self.list_widget.addItem(item)

    def _filter_chats(self, text: str):
        query = text.strip().lower()
        if not query:
            self._populate_list(self.chats)
            return
        filtered = [
            c for c in self.chats
            if query in display_name(c).lower() or query in str(c.get("id") or "").lower()
        ]
        self._populate_list(filtered)

    def _on_forward(self):
        curr = self.list_widget.currentItem()
        if not curr:
            QMessageBox.warning(self, "Select Chat", "Please select a chat to forward to.")
            return
        target_id = curr.data(Qt.ItemDataRole.UserRole)
        if not target_id:
            return

        self.forward_btn.setEnabled(False)
        self.forward_btn.setText("Forwarding...")
        from client.thread_utils import run_in_background
        def _task():
            return api.forward_message(self.message_id, target_id)

        def _on_ok(_):
            QMessageBox.information(self, "Forwarded", "Message forwarded successfully!")
            self.accept()

        def _on_err(err):
            self.forward_btn.setEnabled(True)
            self.forward_btn.setText("Forward")
            QMessageBox.critical(self, "Error", f"Failed to forward message:\n{err}")

        run_in_background(_task, on_success=_on_ok, on_error=_on_err)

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
