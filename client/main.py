#!/usr/bin/env python3
"""
WhatsQT - Native Lightweight WhatsApp Client in Qt
Entry Point
"""

import sys
import os

# Suppress informational font database script warnings
os.environ.setdefault("QT_LOGGING_RULES", "qt.text.font.db=false")

# Add root directory to python path
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt

from client.config import config
from client.theme import apply_theme
from client.main_window import WhatsQTMainWindow

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("WhatsQT")
    app.setOrganizationName("WhatsQT")
    app.setApplicationDisplayName("WhatsQT")

    # Apply Openbox Natura theme
    apply_theme(app, config.theme)

    window = WhatsQTMainWindow()
    window.show()

    sys.exit(app.exec())

if __name__ == "__main__":
    main()
