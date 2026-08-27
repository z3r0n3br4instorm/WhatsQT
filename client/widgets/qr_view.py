"""
Native Qt QR Code Pairing View for WhatsQT.
Displays QR Code received from whatsapp-web.js backend and supports phone number pairing codes.
"""

import base64
import io
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTabWidget, QFrame, QMessageBox
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread
from PyQt6.QtGui import QPixmap, QImage, QPainter, QColor, QFont

from client.api import api

class PairingCodeWorker(QThread):
    code_received = pyqtSignal(str)
    error_occurred = pyqtSignal(str)

    def __init__(self, phone_number: str):
        super().__init__()
        self.phone_number = phone_number

    def run(self):
        try:
            res = api.request_pair_code(self.phone_number)
            code = res.get("pairingCode", "")
            if code:
                self.code_received.emit(code)
            else:
                self.error_occurred.emit("No pairing code returned by server.")
        except Exception as e:
            self.error_occurred.emit(str(e))


class QRPainterWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pixmap = None
        self.setFixedSize(260, 260)

    def set_qr(self, qr_raw: str, data_url: str):
        self.pixmap = None

        # Try data_url first
        if data_url:
            try:
                raw_b64 = data_url.split(",", 1)[1] if "," in data_url else data_url
                raw_bytes = base64.b64decode(raw_b64)
                img = QImage()
                if img.loadFromData(raw_bytes):
                    self.pixmap = QPixmap.fromImage(img)
            except Exception as e:
                print("Data URL decode failed:", e)

        # Fallback to local python qrcode generation from raw string
        if (not self.pixmap or self.pixmap.isNull()) and qr_raw:
            try:
                import qrcode
                qr = qrcode.QRCode(
                    version=1,
                    error_correction=qrcode.constants.ERROR_CORRECT_L,
                    box_size=8,
                    border=2,
                )
                qr.add_data(qr_raw)
                qr.make(fit=True)
                pil_img = qr.make_image(fill_color="black", back_color="white")
                buffer = io.BytesIO()
                pil_img.save(buffer, format="PNG")
                img = QImage()
                if img.loadFromData(buffer.getvalue()):
                    self.pixmap = QPixmap.fromImage(img)
            except Exception as e:
                print("Python qrcode generation failed:", e)

        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect()
        # White background card for QR readability
        painter.fillRect(rect, QColor("#ffffff"))
        painter.setPen(QColor("#000000"))
        painter.drawRect(rect.adjusted(0, 0, -1, -1))

        if self.pixmap and not self.pixmap.isNull():
            target_rect = rect.adjusted(10, 10, -10, -10)
            painter.drawPixmap(target_rect, self.pixmap.scaled(
                target_rect.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            ))
        else:
            painter.setPen(QColor("#555555"))
            painter.setFont(QFont("Fira Sans", 10))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "Waiting for QR Code...")


class QRView(QWidget):
    qr_scanned = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pair_worker = None
        self._init_ui()

    def _init_ui(self):
        from client.theme import current_theme
        theme = current_theme()

        main_layout = QVBoxLayout(self)
        main_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.setContentsMargins(20, 20, 20, 20)

        # Card container
        card = QFrame()
        card.setObjectName("qrCard")
        card.setStyleSheet(f"""
            QFrame#qrCard {{
                background-color: {theme.bg_card};
                border: 1px solid {theme.border};
                border-radius: {theme.border_radius};
                max-width: 480px;
            }}
        """)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 24, 24, 24)
        card_layout.setSpacing(14)

        # Title
        title = QLabel("Link WhatsApp Account")
        title.setStyleSheet(f"font-size: 14pt; font-weight: bold; color: {theme.text_primary};")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(title)

        # Tabs for QR Scan vs Phone Number Pairing
        self.tabs = QTabWidget()

        # Tab 1: QR Code
        qr_tab = QWidget()
        qr_tab_layout = QVBoxLayout(qr_tab)
        qr_tab_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_tab_layout.setSpacing(12)

        # Instructions
        instructions = QLabel(
            "1. Open WhatsApp on your phone\n"
            "2. Tap Menu or Settings and select Linked Devices\n"
            "3. Tap 'Link a device' and point camera at this QR code"
        )
        instructions.setStyleSheet(f"color: {theme.text_secondary}; font-size: 9.5pt; line-height: 1.4;")
        qr_tab_layout.addWidget(instructions)

        # QR Widget
        self.qr_display = QRPainterWidget()
        qr_tab_layout.addWidget(self.qr_display, alignment=Qt.AlignmentFlag.AlignCenter)

        # Refresh / Restart Button
        btn_layout = QHBoxLayout()
        self.refresh_btn = QPushButton("Refresh QR / Restart Session")
        self.refresh_btn.setObjectName("primaryButton")
        self.refresh_btn.clicked.connect(self._restart_session)
        btn_layout.addWidget(self.refresh_btn)
        qr_tab_layout.addLayout(btn_layout)

        self.tabs.addTab(qr_tab, "Scan QR Code")

        # Tab 2: Phone Pairing Code
        pair_tab = QWidget()
        pair_tab_layout = QVBoxLayout(pair_tab)
        pair_tab_layout.setSpacing(12)

        pair_info = QLabel(
            "Enter your phone number with country code (e.g. +1234567890 or 919876543210) to receive an 8-digit pairing code."
        )
        pair_info.setStyleSheet(f"color: {theme.text_secondary}; font-size: 9.5pt;")
        pair_info.setWordWrap(True)
        pair_tab_layout.addWidget(pair_info)

        self.phone_input = QLineEdit()
        self.phone_input.setPlaceholderText("+1234567890")
        pair_tab_layout.addWidget(self.phone_input)

        self.get_code_btn = QPushButton("Get Pairing Code")
        self.get_code_btn.setObjectName("primaryButton")
        self.get_code_btn.clicked.connect(self._request_pairing_code)
        pair_tab_layout.addWidget(self.get_code_btn)

        self.status_loading_lbl = QLabel("")
        self.status_loading_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_loading_lbl.setStyleSheet(f"color: {theme.accent}; font-size: 9.5pt; font-weight: bold;")
        self.status_loading_lbl.setVisible(False)
        pair_tab_layout.addWidget(self.status_loading_lbl)

        self.code_display = QLabel("")
        self.code_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.code_display.setStyleSheet(f"""
            QLabel {{
                font-size: 18pt; font-weight: bold; letter-spacing: 4px;
                color: {theme.accent}; padding: 12px;
                background-color: {theme.bg_input};
                border: 1px solid {theme.border};
                border-radius: {theme.border_radius};
            }}
        """)
        self.code_display.setVisible(False)
        pair_tab_layout.addWidget(self.code_display)
        pair_tab_layout.addStretch()

        self.tabs.addTab(pair_tab, "Link with Phone Number")

        card_layout.addWidget(self.tabs)
        main_layout.addWidget(card)

    def set_qr_data(self, qr_raw: str, qr_data_url: str):
        self.qr_display.set_qr(qr_raw, qr_data_url)

    def _restart_session(self):
        from client.thread_utils import run_in_background
        run_in_background(api.request_restart)
        QMessageBox.information(self, "Restarting", "Restarting WhatsApp Web backend session. Please wait...")

    def _request_pairing_code(self):
        phone = self.phone_input.text().strip()
        if not phone:
            QMessageBox.warning(self, "Missing Input", "Please enter a valid phone number with country code.")
            return

        self.get_code_btn.setEnabled(False)
        self.status_loading_lbl.setText("Requesting pairing code from WhatsApp... (may take up to 20s)")
        self.status_loading_lbl.setVisible(True)
        self.code_display.setVisible(False)

        from client.thread_utils import safe_start_thread
        self._pair_worker = PairingCodeWorker(phone)
        self._pair_worker.code_received.connect(self._on_code_received)
        self._pair_worker.error_occurred.connect(self._on_code_error)
        safe_start_thread(self._pair_worker)

    def _on_code_received(self, code: str):
        self.get_code_btn.setEnabled(True)
        self.status_loading_lbl.setVisible(False)
        self.code_display.setText(code)
        self.code_display.setVisible(True)

    def _on_code_error(self, err: str):
        self.get_code_btn.setEnabled(True)
        self.status_loading_lbl.setVisible(False)
        QMessageBox.critical(self, "Pairing Failed", f"Could not generate pairing code:\n{err}")
