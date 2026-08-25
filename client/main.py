#!/usr/bin/env python3
"""
WhatsQT - Native Lightweight WhatsApp Client in Qt
Entry Point
"""

import faulthandler
import sys
import os

# Turn fatal signals into a readable Python traceback instead of a bare
# "segmentation fault", so crash reports point at the offending code.
faulthandler.enable()

# Suppress informational font database script warnings
os.environ.setdefault("QT_LOGGING_RULES", "qt.text.font.db=false")

# Add root directory to python path
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("WhatsQT")
    app.setOrganizationName("WhatsQT")
    app.setApplicationDisplayName("WhatsQT")

    # Imported only now: these modules build QObject singletons (config, the API
    # client, the auto reply engine) at import time, and a QObject created before
    # the QApplication has no valid thread affinity, which crashes as soon as
    # something gives it a timer.
    from client.config import config
    from client.theme import apply_theme
    from client.main_window import WhatsQTMainWindow

    # Apply Openbox Natura theme
    apply_theme(app, config.theme)

    # Prevent closing child dialogs from minimizing or closing the application
    app.setQuitOnLastWindowClosed(False)

    window = WhatsQTMainWindow()
    window.show()

    sys.exit(app.exec())

if __name__ == "__main__":
    main()
