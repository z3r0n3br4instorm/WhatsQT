"""
Native Emoji Picker Popover for WhatsQT.
Allows browsing categorized emojis with live search and 1-click insertion.
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTabWidget,
    QScrollArea, QGridLayout, QLabel, QPushButton, QLineEdit, QWidget
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QCursor, QFont

EMOJI_CATEGORIES = {
    "Smileys": [
        "😀", "😃", "😄", "😁", "😆", "😅", "🤣", "😂", "🙂", "🙃", "😉", "😊", "😇",
        "🥰", "😍", "🤩", "😘", "😗", "😚", "😋", "😛", "😜", "🤪", "😝", "🤑", "🤗",
        "🤭", "🤫", "🤔", "🤐", "🤨", "😐", "😑", "😶", "😏", "😒", "🙄", "😬", "🤥",
        "😌", "😔", "😪", "🤤", "😴", "😷", "🤒", "🤕", "🤢", "🤮", "🤧", "🥵", "🥶",
        "🥴", "😵", "🤯", "🤠", "🥳", "😎", "🤓", "🧐", "😕", "😟", "🙁", "😮", "😯",
        "😲", "😳", "🥺", "😦", "😧", "😨", "😰", "😥", "😢", "😭", "😱", "😖", "😣",
        "😞", "😓", "😩", "😫", "🥱", "😤", "😡", "😠", "🤬", "😈", "👿", "💀", "☠️",
        "💩", "🤡", "👹", "👺", "👻", "👽", "👾", "🤖"
    ],
    "Gestures": [
        "👋", "🤚", "🖐️", "✋", "🖖", "👌", "🤌", "🤏", "✌️", "🤞", "🤟", "🤘", "🤙",
        "👈", "👉", "👆", "🖕", "👇", "☝️", "👍", "👎", "✊", "👊", "🤛", "🤜", "👏",
        "🙌", "👐", "🤲", "🤝", "🙏", "✍️", "💅", "🤳", "💪", "🦾", "🦿", "🦵", "🦶",
        "👂", "🦻", "👃", "🧠", "🫀", "🫁", "🦷", "🦴", "👀", "👁️", "👅", "👄"
    ],
    "Hearts & Magic": [
        "❤️", "🧡", "💛", "💚", "💙", "💜", "🖤", "🤍", "🤎", "💔", "❣️", "💕", "💞",
        "💓", "💗", "💖", "💘", "💝", "💟", "🔥", "✨", "🌟", "💫", "⭐", "💥", "💯",
        "💢", "💤", "💨", "💣", "💬", "🗨️", "🗯️", "💭", "🎉", "🎊", "🎈", "🎁"
    ],
    "Food & Drink": [
        "🍏", "🍎", "🍐", "🍊", "🍋", "🍌", "🍉", "🍇", "🍓", "🫐", "🍈", "🍒", "🍑",
        "🥭", "🍍", "🥥", "🥝", "🍅", "🥑", "🥦", "🥬", "🥒", "🌶️", "🌽", "🥕", "🥔",
        "🥐", "🍞", "🥖", "🥨", "🧀", "🥚", "🍳", "🥞", "🧇", "🥓", "🥩", "🍗", "🍖",
        "🌭", "🍔", "🍟", "🍕", "🥪", "🌮", "🌯", "🥗", "🥘", "🍝", "🍜", "🍲", "🍣",
        "🍦", "🍧", "🍨", "🍩", "🍪", "🎂", "🍰", "🧁", "🍫", "🍬", "🍭", "☕", "🍵",
        "🧃", "🥤", "🧋", "🍺", "🍻", "🥂", "🍷", "🥃", "🍸", "🍹", "🍾"
    ],
    "Animals & Nature": [
        "🐶", "🐱", "🐭", "🐹", "🐰", "🦊", "🐻", "🐼", "🐨", "🐯", "🦁", "🐮", "🐷",
        "🐸", "🐵", "🐔", "🐧", "🐦", "🦆", "🦅", "🦉", "🦇", "🐺", "🐗", "🐴", "🦄",
        "🐝", "🐛", "🦋", "🐌", "🐞", "🐜", "🦟", "🐢", "🐍", "🦎", "🐙", "🦑", "🦐",
        "🦞", "🦀", "🐡", "🐠", "🐟", "🐬", "🐳", "🦈", "🐊", "🐅", "🐆", "🦓", "🦍",
        "🐘", "🦛", "🦏", "🐪", "🐫", "🦒", "🦘", "🌸", "🌹", "🌺", "🌻", "🌼", "🌷",
        "🌱", "🌲", "🌳", "🌴", "🌵", "🌾", "🌿", "🍀", "🍁", "🍂", "🍃"
    ]
}


class EmojiButton(QPushButton):
    def __init__(self, char: str, parent=None):
        super().__init__(char, parent)
        self.char = char
        self.setFixedSize(34, 34)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        from client.theme import current_theme
        theme = current_theme()
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                border: 1px solid transparent;
                border-radius: 4px;
                font-size: 16pt;
                padding: 0px;
            }}
            QPushButton:hover {{
                background-color: {theme.bg_item_hover};
                border: 1px solid {theme.accent};
            }}
            QPushButton:pressed {{
                background-color: {theme.accent};
            }}
        """)


class EmojiPickerPopover(QDialog):
    emoji_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setFixedSize(350, 380)
        self.setObjectName("emojiPopover")

        from client.theme import current_theme
        theme = current_theme()

        self.setStyleSheet(f"""
            QDialog#emojiPopover {{
                background-color: {theme.bg_window};
                border: 1px solid {theme.border};
                border-radius: {theme.border_radius};
            }}
            QLineEdit#emojiSearch {{
                background-color: {theme.bg_input};
                color: {theme.text_primary};
                border: 1px solid {theme.border};
                border-radius: {theme.border_radius};
                padding: 5px 8px;
                font-size: 9pt;
            }}
            QLineEdit#emojiSearch:focus {{
                border-color: {theme.accent};
            }}
            QTabWidget::pane {{
                border: 1px solid {theme.border_subtle};
                background-color: {theme.bg_chat};
                border-radius: 4px;
            }}
            QTabBar::tab {{
                background-color: {theme.bg_card};
                color: {theme.text_secondary};
                padding: 5px 10px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                font-size: 8.5pt;
                font-weight: bold;
            }}
            QTabBar::tab:selected {{
                background-color: {theme.accent};
                color: {theme.accent_text};
            }}
        """)
        self._init_ui()

    def _init_ui(self):
        from client.theme import current_theme
        theme = current_theme()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # Search bar & close button
        top_bar = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setObjectName("emojiSearch")
        self.search_edit.setPlaceholderText("Search emojis...")
        self.search_edit.textChanged.connect(self._on_search_changed)
        top_bar.addWidget(self.search_edit)

        close_btn = QPushButton("x")
        close_btn.setFixedSize(24, 24)
        close_btn.setStyleSheet(f"background: transparent; border: none; color: {theme.text_muted}; font-weight: bold;")
        close_btn.clicked.connect(self.close)
        top_bar.addWidget(close_btn)
        layout.addLayout(top_bar)

        # Tab Widget for Categories
        self.tabs = QTabWidget()
        self.tab_grids = {}

        for cat_name, emojis in EMOJI_CATEGORIES.items():
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setStyleSheet(f"background-color: {theme.bg_chat}; border: none;")
            container = QWidget()
            container.setStyleSheet(f"background-color: {theme.bg_chat};")
            grid = QGridLayout(container)
            grid.setContentsMargins(4, 4, 4, 4)
            grid.setSpacing(2)

            for idx, em in enumerate(emojis):
                btn = EmojiButton(em)
                btn.clicked.connect(lambda _, c=em: self._on_emoji_clicked(c))
                row = idx // 8
                col = idx % 8
                grid.addWidget(btn, row, col)

            grid.setRowStretch(len(emojis) // 8 + 1, 1)
            scroll.setWidget(container)
            self.tabs.addTab(scroll, cat_name)
            self.tab_grids[cat_name] = (container, grid, emojis)

        layout.addWidget(self.tabs)

        # Search Results Container (hidden by default)
        self.search_scroll = QScrollArea()
        self.search_scroll.setWidgetResizable(True)
        self.search_scroll.setStyleSheet(f"background-color: {theme.bg_chat}; border: none;")
        self.search_container = QWidget()
        self.search_container.setStyleSheet(f"background-color: {theme.bg_chat};")
        self.search_grid = QGridLayout(self.search_container)
        self.search_grid.setContentsMargins(4, 4, 4, 4)
        self.search_grid.setSpacing(2)
        self.search_scroll.setWidget(self.search_container)
        self.search_scroll.setVisible(False)
        layout.addWidget(self.search_scroll)

    def _on_search_changed(self, text: str):
        query = text.strip().lower()
        if not query:
            self.search_scroll.setVisible(False)
            self.tabs.setVisible(True)
            return

        self.tabs.setVisible(False)
        self.search_scroll.setVisible(True)

        # Clear existing search grid
        while self.search_grid.count():
            item = self.search_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        matches = []
        for emojis in EMOJI_CATEGORIES.values():
            for em in emojis:
                if query in em or not matches:
                    if em not in matches:
                        matches.append(em)

        for idx, em in enumerate(matches[:48]):
            btn = EmojiButton(em)
            btn.clicked.connect(lambda _, c=em: self._on_emoji_clicked(c))
            row = idx // 8
            col = idx % 8
            self.search_grid.addWidget(btn, row, col)

    def _on_emoji_clicked(self, char: str):
        self.emoji_selected.emit(char)
        self.close()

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
