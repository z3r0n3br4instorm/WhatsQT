"""
Theme system for WhatsQT, matching Openbox Natura, GTK Dank Colors, and classic desktop aesthetics.
"""

from PyQt6.QtGui import QColor, QFont, QPalette
from PyQt6.QtWidgets import QApplication

NATURA_DARK_QSS = """
/* WhatsQT Natura Dark Theme (Openbox Natura + Dank Colors) */

QMainWindow, QDialog, QWidget#centralWidget {
    background-color: #101418;
    color: #e0e2e8;
    font-family: 'Fira Sans', 'Noto Sans Sinhala', 'Noto Sans', 'DejaVu Sans', 'Noto Color Emoji', sans-serif;
    font-size: 10pt;
}

QMenuBar {
    background-color: #5c4e45;
    color: #f9f2ee;
    border-bottom: 1px solid #000000;
    font-weight: bold;
    padding: 2px;
}

QMenuBar::item {
    background: transparent;
    padding: 4px 10px;
    border-radius: 2px;
}

QMenuBar::item:selected {
    background-color: #51443e;
    color: #ffffff;
}

QMenu {
    background-color: #1d2024;
    color: #e0e2e8;
    border: 1px solid #000000;
    padding: 4px;
}

QMenu::item {
    padding: 6px 24px 6px 12px;
    border-radius: 2px;
}

QMenu::item:selected {
    background-color: #5c4e45;
    color: #ffffff;
}

QMenu::separator {
    height: 1px;
    background: #333842;
    margin: 4px 8px;
}

QStatusBar {
    background-color: #1d2024;
    color: #919191;
    border-top: 1px solid #000000;
    font-size: 9pt;
}

QStatusBar::item {
    border: none;
}

/* Splitter */
QSplitter::handle {
    background-color: #000000;
}
QSplitter::handle:horizontal {
    width: 2px;
}
QSplitter::handle:vertical {
    height: 2px;
}

/* Text Inputs */
QLineEdit, QTextEdit, QPlainTextEdit {
    background-color: #16191d;
    color: #e0e2e8;
    border: 1px solid #333842;
    border-radius: 4px;
    padding: 6px 10px;
    selection-background-color: #42a5f5;
    selection-color: #000000;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border: 1px solid #5c4e45;
    background-color: #191d22;
}

/* Buttons */
QPushButton {
    background-color: #1d2024;
    color: #e0e2e8;
    border: 1px solid #3d444e;
    border-radius: 4px;
    padding: 6px 14px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #282d33;
    border-color: #5c4e45;
    color: #ffffff;
}

QPushButton:pressed {
    background-color: #51443e;
    border-color: #000000;
    color: #ffffff;
}

QPushButton:disabled {
    background-color: #16191d;
    color: #5c6370;
    border-color: #282c34;
}

QPushButton#primaryButton {
    background-color: #5c4e45;
    color: #ffffff;
    border: 1px solid #7d6b5e;
    font-weight: bold;
}

QPushButton#primaryButton:hover {
    background-color: #6a5a50;
    border-color: #8f7b6d;
}

QPushButton#primaryButton:pressed {
    background-color: #4a3e37;
}

/* Filter Segmented Buttons (All, Unread, Groups) */
QPushButton#filterBtn, QPushButton#filterBtnActive {
    background-color: #16191d;
    color: #9da5b4;
    border: 1px solid #2d333b;
    border-radius: 4px;
    padding: 5px 0px;
    font-size: 8.5pt;
    font-weight: 600;
    min-height: 24px;
}

QPushButton#filterBtn:hover {
    background-color: #21252b;
    color: #ffffff;
    border-color: #444c56;
}

QPushButton#filterBtnActive {
    background-color: #5c4e45;
    color: #ffffff;
    border: 1px solid #7d6b5e;
    font-weight: bold;
}

QPushButton#filterBtnActive:hover {
    background-color: #6a5a50;
    border-color: #8f7b6d;
}

/* Icon Buttons (Attach, Sticker, Send) */
QPushButton#iconButton {
    background-color: #1d2024;
    border: 1px solid #333842;
    border-radius: 4px;
    padding: 4px;
}

QPushButton#iconButton:hover {
    background-color: #282d33;
    border-color: #5c4e45;
}

QPushButton#sendButton {
    background-color: #5c4e45;
    border: 1px solid #7d6b5e;
    border-radius: 4px;
    padding: 4px;
}

QPushButton#sendButton:hover {
    background-color: #6a5a50;
    border-color: #8f7b6d;
}

QPushButton#sendButton:pressed {
    background-color: #4a3e37;
}

/* Tab Widget */
QTabWidget::pane {
    border: 1px solid #000000;
    background-color: #1d2024;
}

QTabBar::tab {
    background-color: #101418;
    color: #919191;
    border: 1px solid #282c32;
    border-bottom: none;
    padding: 6px 14px;
    margin-right: 2px;
    border-top-left-radius: 3px;
    border-top-right-radius: 3px;
}

QTabBar::tab:selected {
    background-color: #1d2024;
    color: #e0e2e8;
    border-color: #000000;
    border-bottom: 2px solid #5c4e45;
}

QTabBar::tab:hover:!selected {
    background-color: #16191d;
    color: #ffffff;
}

/* Scroll Bars */
QScrollBar:vertical {
    background: #101418;
    width: 8px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #2a2f36;
    min-height: 20px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #5c4e45;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    background: #101418;
    height: 8px;
    margin: 0px;
}

QScrollBar::handle:horizontal {
    background: #2a2f36;
    min-width: 20px;
    border-radius: 4px;
}

QScrollBar::handle:horizontal:hover {
    background: #5c4e45;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

/* Tooltips & Balloon Notifications */
QToolTip, QBalloonTip, QWidget#QBalloonTip, QLabel#qballoon_tip {
    background-color: #1d2024;
    color: #f0f2f5;
    border: 1px solid #5c4e45;
    padding: 6px 10px;
    border-radius: 4px;
    font-family: 'Fira Sans', sans-serif;
    font-size: 9.5pt;
}

/* Labels */
QLabel#sectionHeader {
    color: #f9f2ee;
    font-weight: bold;
    font-size: 11pt;
    padding: 4px 0px;
}

QLabel#mutedLabel {
    color: #8c929a;
    font-size: 9pt;
}

QLabel#badgeLabel {
    background-color: #42a5f5;
    color: #000000;
    font-weight: bold;
    font-size: 8pt;
    border-radius: 9px;
    padding: 2px 6px;
}
"""

NATURA_LIGHT_QSS = """
/* WhatsQT Natura Light Theme */

QMainWindow, QDialog, QWidget#centralWidget {
    background-color: #f9f2ee;
    color: #101418;
    font-family: 'Fira Sans', 'Segoe UI', 'DejaVu Sans', sans-serif;
    font-size: 10pt;
}

QMenuBar {
    background-color: #5c4e45;
    color: #ffffff;
    border-bottom: 1px solid #000000;
    font-weight: bold;
    padding: 2px;
}

QMenuBar::item:selected {
    background-color: #51443e;
}

QMenu {
    background-color: #f9f2ee;
    color: #101418;
    border: 1px solid #000000;
}

QMenu::item:selected {
    background-color: #5c4e45;
    color: #ffffff;
}

QStatusBar {
    background-color: #f0ece3;
    color: #5c4e45;
    border-top: 1px solid #bfbfbf;
}

QLineEdit, QTextEdit, QPlainTextEdit {
    background-color: #ffffff;
    color: #101418;
    border: 1px solid #bfbfbf;
    border-radius: 4px;
    padding: 6px 10px;
}

QLineEdit:focus, QTextEdit:focus {
    border: 1px solid #5c4e45;
}

QPushButton {
    background-color: #f0ece3;
    color: #101418;
    border: 1px solid #bfbfbf;
    border-radius: 3px;
    padding: 6px 14px;
}

QPushButton:hover {
    background-color: #e5e0d7;
    border-color: #5c4e45;
}

QPushButton#primaryButton {
    background-color: #5c4e45;
    color: #ffffff;
    border: 1px solid #000000;
}
"""

class Theme:
    # Color Constants for custom painters
    BG_WINDOW = QColor("#101418")
    BG_SIDEBAR = QColor("#1d2024")
    BG_CHAT = QColor("#101418")
    BG_ITEM_HOVER = QColor("#282c32")
    BG_ITEM_SELECTED = QColor("#363d47")
    
    TEXT_PRIMARY = QColor("#e0e2e8")
    TEXT_SECONDARY = QColor("#919191")
    TEXT_MUTED = QColor("#666b73")
    
    # Message bubbles
    BUBBLE_INBOUND_BG = QColor("#1d2024")
    BUBBLE_INBOUND_BORDER = QColor("#2b3038")
    BUBBLE_INBOUND_TEXT = QColor("#e0e2e8")
    
    BUBBLE_OUTBOUND_BG = QColor("#1b382b") # WhatsApp deep green
    BUBBLE_OUTBOUND_BORDER = QColor("#28523f")
    BUBBLE_OUTBOUND_TEXT = QColor("#e0e2e8")
    
    ACCENT_BROWN = QColor("#5c4e45")
    ACCENT_BROWN_DARK = QColor("#51443e")
    ACCENT_BLUE = QColor("#42a5f5")
    ACCENT_GREEN = QColor("#4caf50")
    ACCENT_RED = QColor("#ef5350")
    
    BORDER_COLOR = QColor("#000000")
    BORDER_SUBTLE = QColor("#2c313a")

def apply_theme(app: QApplication, theme_name: str = "natura_dark"):
    font = QFont("Fira Sans", 10)
    font.setFamilies(["Fira Sans", "Noto Sans Sinhala", "Noto Sans", "DejaVu Sans", "Noto Color Emoji", "sans-serif"])
    app.setFont(font)
    
    if theme_name == "natura_light":
        app.setStyleSheet(NATURA_LIGHT_QSS)
    elif theme_name == "classic_light":
        app.setStyleSheet(NATURA_LIGHT_QSS)
    elif theme_name == "system":
        app.setStyleSheet("")
    else: # Default natura_dark
        app.setStyleSheet(NATURA_DARK_QSS)
