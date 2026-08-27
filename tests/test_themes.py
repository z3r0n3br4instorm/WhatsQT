import sys
import os
sys.path.insert(0, os.path.abspath("."))
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt

from client.theme import (
    apply_theme, current_theme, AVAILABLE_THEMES,
    resolve_qt_palette, resolve_gtk3_palette, resolve_gtk2_palette,
    resolve_windows_palette, resolve_natura_dark_palette, resolve_natura_light_palette,
    build_stylesheet
)
from client.widgets.chat_item import ChatItemWidget
from client.widgets.message_bubble import MessageBubble, AudioPlayerWidget
from client.widgets.chat_view import ChatView
from client.widgets.settings_dialog import SettingsDialog
from client.widgets.forward_dialog import ForwardMessageDialog
from client.widgets.emoji_picker import EmojiPickerPopover
from client.widgets.sticker_picker import StickerPickerPopover
from client.main_window import WhatsQTMainWindow


def test_theme_resolvers(app):
    qt_theme = resolve_qt_palette(app)
    assert qt_theme.name == "qt"
    assert qt_theme.bg_window
    assert qt_theme.accent

    gtk3_theme = resolve_gtk3_palette()
    assert gtk3_theme.name == "gtk3"
    assert gtk3_theme.accent == "#3584e4"

    gtk2_theme = resolve_gtk2_palette()
    assert gtk2_theme.name == "gtk2"
    assert gtk2_theme.accent == "#4b6983"

    win_theme = resolve_windows_palette()
    assert win_theme.name == "windows"
    assert win_theme.accent == "#000080"
    assert win_theme.border_radius in ("0px", "2px")

    natura_dark = resolve_natura_dark_palette()
    assert natura_dark.name == "natura_dark"
    assert natura_dark.accent == "#5c4e45"

    natura_light = resolve_natura_light_palette()
    assert natura_light.name == "natura_light"
    assert natura_light.accent == "#5c4e45"


def test_stylesheet_generation(app):
    for theme_id, _ in AVAILABLE_THEMES:
        apply_theme(app, theme_id)
        theme = current_theme()
        qss = build_stylesheet(theme)
        assert len(qss) > 500
        assert theme.bg_window in qss or theme.bg_card in qss


def test_widget_live_theming(app):
    mock_chat = {
        "id": "1234567890@c.us",
        "name": "Alice Smith",
        "unreadCount": 3,
        "isGroup": False,
        "isMuted": False,
        "timestamp": 1700000000,
        "lastMessage": {
            "body": "Hello there!",
            "fromMe": False,
            "timestamp": 1700000000
        }
    }
    mock_msg_in = {
        "id": "msg_001",
        "fromMe": False,
        "body": "Hi, how are you?",
        "timestamp": 1700000000,
        "type": "chat"
    }
    mock_msg_out = {
        "id": "msg_002",
        "fromMe": True,
        "body": "Doing great, thanks!",
        "timestamp": 1700000005,
        "ack": 3,
        "type": "chat"
    }

    chat_item = ChatItemWidget(mock_chat)
    bubble_in = MessageBubble(mock_msg_in)
    bubble_out = MessageBubble(mock_msg_out)
    chat_view = ChatView()
    chat_view.load_chat(mock_chat)

    for theme_id, _ in AVAILABLE_THEMES:
        apply_theme(app, theme_id)
        chat_item.refresh_theme()
        bubble_in.refresh_theme()
        bubble_out.refresh_theme()
        chat_view.refresh_theme()


def test_main_window_live_switching(app):
    win = WhatsQTMainWindow()
    for theme_id, _ in AVAILABLE_THEMES:
        win._set_theme(theme_id)
        assert current_theme().name == theme_id


if __name__ == "__main__":
    app = QApplication.instance() or QApplication(sys.argv)
    print("Running test_theme_resolvers...")
    test_theme_resolvers(app)
    print("Running test_stylesheet_generation...")
    test_stylesheet_generation(app)
    print("Running test_widget_live_theming...")
    test_widget_live_theming(app)
    print("Running test_main_window_live_switching...")
    test_main_window_live_switching(app)
    print("All unit tests passed successfully!")
