"""
Theme system for WhatsQT.
Supports dynamic system Qt color palette, GTK 3, GTK 2, Windows, and Natura themes.
"""

import os
import subprocess
from dataclasses import dataclass
from PyQt6.QtGui import QColor, QFont, QPalette
from PyQt6.QtWidgets import QApplication, QStyleFactory

THEME_QT = "qt"
THEME_GTK3 = "gtk3"
THEME_GTK2 = "gtk2"
THEME_WINDOWS = "windows"
THEME_NATURA_DARK = "natura_dark"
THEME_NATURA_LIGHT = "natura_light"

# Component style variants. Cyberpunk skins re-shape the widgets themselves
# (sharp corners, neon outlines, monospace type) instead of only recolouring them.
VARIANT_STANDARD = "standard"
VARIANT_CYBERPUNK = "cyberpunk"

SANS_FONT_FAMILY = "'Fira Sans', 'Noto Sans Sinhala', 'Noto Sans', 'DejaVu Sans', 'Segoe UI', sans-serif"
MONO_FONT_FAMILY = "'JetBrains Mono', 'Fira Code', 'Fira Mono', 'DejaVu Sans Mono', 'Noto Sans Mono', 'Courier New', monospace"

# Desktop themes; the editor-inspired palettes are registered further down.
DESKTOP_THEMES = [
    (THEME_QT, "Qt (System Palette)"),
    (THEME_GTK3, "GTK 3"),
    (THEME_GTK2, "GTK 2 / Classic"),
    (THEME_WINDOWS, "Windows"),
    (THEME_NATURA_DARK, "Natura Dark (Openbox)"),
    (THEME_NATURA_LIGHT, "Natura Light"),
]

def color_luminance(c: QColor) -> float:
    return 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()

def is_dark_color(c: QColor) -> bool:
    return color_luminance(c) < 128

def blend_colors(c1: QColor, c2: QColor, ratio: float) -> QColor:
    r = int(c1.red() * (1.0 - ratio) + c2.red() * ratio)
    g = int(c1.green() * (1.0 - ratio) + c2.green() * ratio)
    b = int(c1.blue() * (1.0 - ratio) + c2.blue() * ratio)
    return QColor(max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))

def hex_to_qcolor(h: str) -> QColor:
    if h.startswith("#"):
        return QColor(h)
    return QColor(f"#{h}")

def is_system_gtk_dark() -> bool:
    """Detect if system GTK configuration prefers dark theme."""
    # 1. Check gsettings
    try:
        cs = subprocess.check_output(
            ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
            stderr=subprocess.DEVNULL
        ).decode().strip().lower()
        if "prefer-dark" in cs or "dark" in cs:
            return True
    except Exception:
        pass

    try:
        gt = subprocess.check_output(
            ["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"],
            stderr=subprocess.DEVNULL
        ).decode().strip().lower()
        if "dark" in gt or "black" in gt:
            return True
    except Exception:
        pass

    # 2. Check gtk-3.0 settings.ini
    gtk3_path = os.path.expanduser("~/.config/gtk-3.0/settings.ini")
    if os.path.exists(gtk3_path):
        try:
            with open(gtk3_path, "r", errors="ignore") as f:
                content = f.read().lower()
                if "prefer-dark-theme = 1" in content or "prefer-dark-theme=1" in content or "-dark" in content:
                    return True
        except Exception:
            pass

    # 3. Check gtk-4.0 settings.ini
    gtk4_path = os.path.expanduser("~/.config/gtk-4.0/settings.ini")
    if os.path.exists(gtk4_path):
        try:
            with open(gtk4_path, "r", errors="ignore") as f:
                content = f.read().lower()
                if "prefer-dark-theme=1" in content or "-dark" in content:
                    return True
        except Exception:
            pass

    return False


@dataclass
class ThemeColors:
    name: str
    display_name: str
    is_dark: bool

    # Main backgrounds
    bg_window: str
    bg_sidebar: str
    bg_chat: str
    bg_header: str
    bg_input: str
    bg_input_focus: str
    bg_card: str

    # Item hover / selection
    bg_item_hover: str
    bg_item_selected: str

    # Text
    text_primary: str
    text_secondary: str
    text_muted: str

    # Borders
    border: str
    border_subtle: str

    # Accents & Buttons
    accent: str
    accent_hover: str
    accent_pressed: str
    accent_text: str

    # Message Bubbles
    bubble_inbound_bg: str
    bubble_inbound_border: str
    bubble_inbound_text: str

    bubble_outbound_bg: str
    bubble_outbound_border: str
    bubble_outbound_text: str

    # Quotes / Replying
    quote_bg: str
    quote_bar: str
    quote_title: str
    quote_text: str

    # Unread Badges
    badge_bg: str
    badge_text: str
    badge_muted_bg: str
    badge_muted_text: str

    # Scrollbars
    scrollbar_bg: str
    scrollbar_handle: str
    scrollbar_handle_hover: str

    # Menus & Toolbars
    menu_bg: str
    menu_text: str
    menu_hover_bg: str
    menu_hover_text: str

    # Status Bar
    status_bar_bg: str
    status_bar_text: str

    # Style settings
    style_factory_name: str = "Fusion"
    border_radius: str = "4px"
    font_family: str = "'Fira Sans', 'Noto Sans Sinhala', 'Noto Sans', 'DejaVu Sans', 'Segoe UI', sans-serif"

    # Component style knobs (used by the variant-aware widgets)
    variant: str = VARIANT_STANDARD
    accent_alt: str = ""          # secondary accent (neon cyan/magenta on cyberpunk skins)
    glow: str = ""                # neon glow colour; empty disables glow painting
    bubble_radius: str = ""       # falls back to border_radius
    badge_radius: str = "9px"
    avatar_shape: str = "circle"  # circle | hex
    uppercase_labels: bool = False
    mono: bool = False
    bg_item_selected_text: str = ""  # falls back to accent_text

    @property
    def bubble_corner(self) -> str:
        return self.bubble_radius or self.border_radius

    @property
    def selected_text(self) -> str:
        return self.bg_item_selected_text or self.accent_text

    @property
    def glow_color(self) -> str:
        return self.glow or self.accent

    @property
    def alt_accent(self) -> str:
        return self.accent_alt or self.accent

    @property
    def is_cyberpunk(self) -> bool:
        return self.variant == VARIANT_CYBERPUNK


def resolve_qt_palette(app: QApplication = None) -> ThemeColors:
    """Extract colors dynamically from the system Qt palette."""
    pal = app.palette() if app else QApplication.palette()
    win_col = pal.color(QPalette.ColorRole.Window)
    is_dark = is_dark_color(win_col)

    win_text_col = pal.color(QPalette.ColorRole.WindowText)
    base_col = pal.color(QPalette.ColorRole.Base)
    text_col = pal.color(QPalette.ColorRole.Text)
    high_col = pal.color(QPalette.ColorRole.Highlight)
    high_text_col = pal.color(QPalette.ColorRole.HighlightedText)
    mid_col = pal.color(QPalette.ColorRole.Mid)
    dark_col = pal.color(QPalette.ColorRole.Dark)

    # Calculate sidebar, header, and card colors
    if is_dark:
        bg_sidebar = blend_colors(win_col, QColor("#000000"), 0.15).name()
        bg_chat = base_col.name() if is_dark_color(base_col) else blend_colors(win_col, QColor("#000000"), 0.25).name()
        bg_header = blend_colors(win_col, QColor("#ffffff"), 0.05).name()
        bg_input = base_col.name() if is_dark_color(base_col) else blend_colors(win_col, QColor("#000000"), 0.1).name()
        bg_input_focus = blend_colors(QColor(bg_input), QColor("#ffffff"), 0.05).name()
        bg_card = blend_colors(win_col, QColor("#000000"), 0.1).name()
        bg_item_hover = blend_colors(win_col, QColor("#ffffff"), 0.12).name()
        bg_item_selected = high_col.name()
        text_primary = text_col.name() if not is_dark_color(text_col) else "#e0e2e8"
        text_secondary = blend_colors(QColor(text_primary), win_col, 0.4).name()
        text_muted = blend_colors(QColor(text_primary), win_col, 0.6).name()
        border = dark_col.name() if dark_col.isValid() else "#333842"
        border_subtle = blend_colors(QColor(border), win_col, 0.5).name()
        
        accent = high_col.name() if high_col.isValid() else "#42a5f5"
        accent_hover = blend_colors(QColor(accent), QColor("#ffffff"), 0.15).name()
        accent_pressed = blend_colors(QColor(accent), QColor("#000000"), 0.2).name()
        accent_text = high_text_col.name() if high_text_col.isValid() else "#ffffff"

        bubble_inbound_bg = blend_colors(win_col, QColor("#ffffff"), 0.08).name()
        bubble_inbound_border = blend_colors(QColor(bubble_inbound_bg), QColor(border), 0.5).name()
        bubble_inbound_text = text_primary

        bubble_outbound_bg = "#005c4b" if is_dark else "#d9fdd3"
        bubble_outbound_border = "#02735e" if is_dark else "#c4ebbe"
        bubble_outbound_text = "#ffffff" if is_dark else "#111b21"

        quote_bg = "rgba(0, 0, 0, 0.35)"
        quote_bar = accent
        quote_title = accent
        quote_text = text_secondary

        badge_bg = accent
        badge_text = accent_text
        badge_muted_bg = "#50555e"
        badge_muted_text = "#ffffff"

        scrollbar_bg = bg_chat
        scrollbar_handle = blend_colors(win_col, QColor("#ffffff"), 0.15).name()
        scrollbar_handle_hover = accent

        menu_bg = bg_sidebar
        menu_text = text_primary
        menu_hover_bg = accent
        menu_hover_text = accent_text

        status_bar_bg = bg_header
        status_bar_text = text_secondary
    else:
        # Light system palette
        bg_sidebar = blend_colors(win_col, QColor("#000000"), 0.04).name()
        bg_chat = base_col.name() if not is_dark_color(base_col) else "#ffffff"
        bg_header = blend_colors(win_col, QColor("#000000"), 0.03).name()
        bg_input = base_col.name() if not is_dark_color(base_col) else "#ffffff"
        bg_input_focus = "#ffffff"
        bg_card = blend_colors(win_col, QColor("#000000"), 0.02).name()
        bg_item_hover = blend_colors(win_col, QColor("#000000"), 0.06).name()
        bg_item_selected = high_col.name()
        text_primary = text_col.name() if is_dark_color(text_col) else "#101418"
        text_secondary = blend_colors(QColor(text_primary), win_col, 0.45).name()
        text_muted = blend_colors(QColor(text_primary), win_col, 0.65).name()
        border = mid_col.name() if mid_col.isValid() else "#d0d0d0"
        border_subtle = blend_colors(QColor(border), win_col, 0.5).name()

        accent = high_col.name() if high_col.isValid() else "#308cc6"
        accent_hover = blend_colors(QColor(accent), QColor("#ffffff"), 0.15).name()
        accent_pressed = blend_colors(QColor(accent), QColor("#000000"), 0.2).name()
        accent_text = high_text_col.name() if high_text_col.isValid() else "#ffffff"

        bubble_inbound_bg = "#f0f2f5"
        bubble_inbound_border = "#e2e5e9"
        bubble_inbound_text = "#111b21"

        bubble_outbound_bg = "#d9fdd3"
        bubble_outbound_border = "#c4ebbe"
        bubble_outbound_text = "#111b21"

        quote_bg = "rgba(0, 0, 0, 0.05)"
        quote_bar = accent
        quote_title = accent
        quote_text = text_secondary

        badge_bg = accent
        badge_text = accent_text
        badge_muted_bg = "#8c929a"
        badge_muted_text = "#ffffff"

        scrollbar_bg = bg_chat
        scrollbar_handle = blend_colors(win_col, QColor("#000000"), 0.2).name()
        scrollbar_handle_hover = accent

        menu_bg = "#ffffff"
        menu_text = text_primary
        menu_hover_bg = accent
        menu_hover_text = accent_text

        status_bar_bg = bg_header
        status_bar_text = text_secondary

    return ThemeColors(
        name=THEME_QT,
        display_name="Qt (System Palette)",
        is_dark=is_dark,
        bg_window=win_col.name(),
        bg_sidebar=bg_sidebar,
        bg_chat=bg_chat,
        bg_header=bg_header,
        bg_input=bg_input,
        bg_input_focus=bg_input_focus,
        bg_card=bg_card,
        bg_item_hover=bg_item_hover,
        bg_item_selected=bg_item_selected,
        text_primary=text_primary,
        text_secondary=text_secondary,
        text_muted=text_muted,
        border=border,
        border_subtle=border_subtle,
        accent=accent,
        accent_hover=accent_hover,
        accent_pressed=accent_pressed,
        accent_text=accent_text,
        bubble_inbound_bg=bubble_inbound_bg,
        bubble_inbound_border=bubble_inbound_border,
        bubble_inbound_text=bubble_inbound_text,
        bubble_outbound_bg=bubble_outbound_bg,
        bubble_outbound_border=bubble_outbound_border,
        bubble_outbound_text=bubble_outbound_text,
        quote_bg=quote_bg,
        quote_bar=quote_bar,
        quote_title=quote_title,
        quote_text=quote_text,
        badge_bg=badge_bg,
        badge_text=badge_text,
        badge_muted_bg=badge_muted_bg,
        badge_muted_text=badge_muted_text,
        scrollbar_bg=scrollbar_bg,
        scrollbar_handle=scrollbar_handle,
        scrollbar_handle_hover=scrollbar_handle_hover,
        menu_bg=menu_bg,
        menu_text=menu_text,
        menu_hover_bg=menu_hover_bg,
        menu_hover_text=menu_hover_text,
        status_bar_bg=status_bar_bg,
        status_bar_text=status_bar_text,
        style_factory_name="Fusion",
        border_radius="4px",
    )


def resolve_gtk3_palette() -> ThemeColors:
    """Produce authentic GTK 3 (Adwaita / GNOME) theme colors."""
    is_dark = is_system_gtk_dark()
    if is_dark:
        return ThemeColors(
            name=THEME_GTK3,
            display_name="GTK 3 (Dark)",
            is_dark=True,
            bg_window="#242424",
            bg_sidebar="#1e1e1e",
            bg_chat="#1e1e1e",
            bg_header="#2e2e2e",
            bg_input="#2d2d2d",
            bg_input_focus="#353535",
            bg_card="#2e2e2e",
            bg_item_hover="#333333",
            bg_item_selected="#3584e4",
            text_primary="#ffffff",
            text_secondary="#b0b0b0",
            text_muted="#7a7a7a",
            border="#3a3a3a",
            border_subtle="#2c2c2c",
            accent="#3584e4",
            accent_hover="#5097ea",
            accent_pressed="#1c71d8",
            accent_text="#ffffff",
            bubble_inbound_bg="#2e2e2e",
            bubble_inbound_border="#3a3a3a",
            bubble_inbound_text="#ffffff",
            bubble_outbound_bg="#1e4635",
            bubble_outbound_border="#2a5f4a",
            bubble_outbound_text="#ffffff",
            quote_bg="rgba(0, 0, 0, 0.4)",
            quote_bar="#3584e4",
            quote_title="#78aeed",
            quote_text="#b0b0b0",
            badge_bg="#3584e4",
            badge_text="#ffffff",
            badge_muted_bg="#50555e",
            badge_muted_text="#ffffff",
            scrollbar_bg="#1e1e1e",
            scrollbar_handle="#454545",
            scrollbar_handle_hover="#3584e4",
            menu_bg="#2a2a2a",
            menu_text="#ffffff",
            menu_hover_bg="#3584e4",
            menu_hover_text="#ffffff",
            status_bar_bg="#2e2e2e",
            status_bar_text="#b0b0b0",
            style_factory_name="Fusion",
            border_radius="5px",
        )
    else:
        return ThemeColors(
            name=THEME_GTK3,
            display_name="GTK 3 (Light)",
            is_dark=False,
            bg_window="#fafafa",
            bg_sidebar="#ebebeb",
            bg_chat="#ffffff",
            bg_header="#f0f0f0",
            bg_input="#ffffff",
            bg_input_focus="#ffffff",
            bg_card="#f4f4f4",
            bg_item_hover="#e4e4e4",
            bg_item_selected="#1c71d8",
            text_primary="#2e3436",
            text_secondary="#5e6164",
            text_muted="#888a85",
            border="#cdc7c2",
            border_subtle="#e1dedb",
            accent="#1c71d8",
            accent_hover="#3584e4",
            accent_pressed="#15539e",
            accent_text="#ffffff",
            bubble_inbound_bg="#f0f2f5",
            bubble_inbound_border="#e2e5e9",
            bubble_inbound_text="#2e3436",
            bubble_outbound_bg="#d9fdd3",
            bubble_outbound_border="#c4ebbe",
            bubble_outbound_text="#111b21",
            quote_bg="rgba(0, 0, 0, 0.05)",
            quote_bar="#1c71d8",
            quote_title="#1c71d8",
            quote_text="#5e6164",
            badge_bg="#1c71d8",
            badge_text="#ffffff",
            badge_muted_bg="#888a85",
            badge_muted_text="#ffffff",
            scrollbar_bg="#ffffff",
            scrollbar_handle="#c0c0c0",
            scrollbar_handle_hover="#1c71d8",
            menu_bg="#ffffff",
            menu_text="#2e3436",
            menu_hover_bg="#1c71d8",
            menu_hover_text="#ffffff",
            status_bar_bg="#f0f0f0",
            status_bar_text="#5e6164",
            style_factory_name="Fusion",
            border_radius="5px",
        )


def resolve_gtk2_palette() -> ThemeColors:
    """Produce classic GTK 2 (Clearlooks / classic desktop) theme colors."""
    return ThemeColors(
        name=THEME_GTK2,
        display_name="GTK 2 / Classic (Clearlooks)",
        is_dark=False,
        bg_window="#edeceb",
        bg_sidebar="#e3e1de",
        bg_chat="#ffffff",
        bg_header="#dedcd8",
        bg_input="#ffffff",
        bg_input_focus="#ffffff",
        bg_card="#e8e6e3",
        bg_item_hover="#dfddd9",
        bg_item_selected="#4b6983",
        text_primary="#1a1a1a",
        text_secondary="#4e5154",
        text_muted="#787b7e",
        border="#b6b3af",
        border_subtle="#cfcbc7",
        accent="#4b6983",
        accent_hover="#5d7f9d",
        accent_pressed="#3c546a",
        accent_text="#ffffff",
        bubble_inbound_bg="#f5f4f1",
        bubble_inbound_border="#d8d5cf",
        bubble_inbound_text="#1a1a1a",
        bubble_outbound_bg="#daf0da",
        bubble_outbound_border="#b4dcb4",
        bubble_outbound_text="#111b21",
        quote_bg="rgba(0, 0, 0, 0.05)",
        quote_bar="#4b6983",
        quote_title="#4b6983",
        quote_text="#4e5154",
        badge_bg="#4b6983",
        badge_text="#ffffff",
        badge_muted_bg="#787b7e",
        badge_muted_text="#ffffff",
        scrollbar_bg="#ffffff",
        scrollbar_handle="#b6b3af",
        scrollbar_handle_hover="#4b6983",
        menu_bg="#edeceb",
        menu_text="#1a1a1a",
        menu_hover_bg="#4b6983",
        menu_hover_text="#ffffff",
        status_bar_bg="#dedcd8",
        status_bar_text="#4e5154",
        style_factory_name="Fusion",
        border_radius="3px",
    )


def resolve_windows_palette() -> ThemeColors:
    """Produce classic Windows 3D / standard theme colors."""
    return ThemeColors(
        name=THEME_WINDOWS,
        display_name="Windows",
        is_dark=False,
        bg_window="#dfdfdf",
        bg_sidebar="#d4d0c8",
        bg_chat="#ffffff",
        bg_header="#d4d0c8",
        bg_input="#ffffff",
        bg_input_focus="#ffffff",
        bg_card="#ece9d8",
        bg_item_hover="#e8e8e8",
        bg_item_selected="#000080",
        text_primary="#000000",
        text_secondary="#404040",
        text_muted="#707070",
        border="#808080",
        border_subtle="#a0a0a0",
        accent="#000080",
        accent_hover="#1020a0",
        accent_pressed="#000060",
        accent_text="#ffffff",
        bubble_inbound_bg="#f2f2f2",
        bubble_inbound_border="#bfbfbf",
        bubble_inbound_text="#000000",
        bubble_outbound_bg="#dcf8c6",
        bubble_outbound_border="#a8df90",
        bubble_outbound_text="#000000",
        quote_bg="rgba(0, 0, 0, 0.05)",
        quote_bar="#000080",
        quote_title="#000080",
        quote_text="#404040",
        badge_bg="#000080",
        badge_text="#ffffff",
        badge_muted_bg="#707070",
        badge_muted_text="#ffffff",
        scrollbar_bg="#ffffff",
        scrollbar_handle="#c0c0c0",
        scrollbar_handle_hover="#808080",
        menu_bg="#dfdfdf",
        menu_text="#000000",
        menu_hover_bg="#000080",
        menu_hover_text="#ffffff",
        status_bar_bg="#d4d0c8",
        status_bar_text="#000000",
        style_factory_name="Windows",
        border_radius="2px",
    )


def resolve_natura_dark_palette() -> ThemeColors:
    """Original Openbox Natura Dark + Dank Colors palette."""
    return ThemeColors(
        name=THEME_NATURA_DARK,
        display_name="Natura Dark (Openbox)",
        is_dark=True,
        bg_window="#101418",
        bg_sidebar="#1d2024",
        bg_chat="#101418",
        bg_header="#1d2024",
        bg_input="#16191d",
        bg_input_focus="#191d22",
        bg_card="#14171a",
        bg_item_hover="#282c32",
        bg_item_selected="#363d47",
        text_primary="#e0e2e8",
        text_secondary="#9da5b4",
        text_muted="#8c929a",
        border="#333842",
        border_subtle="#2c313a",
        accent="#5c4e45",
        accent_hover="#6a5a50",
        accent_pressed="#4a3e37",
        accent_text="#ffffff",
        bubble_inbound_bg="#1d2024",
        bubble_inbound_border="#2d333b",
        bubble_inbound_text="#e0e2e8",
        bubble_outbound_bg="#27211e",
        bubble_outbound_border="#5c4e45",
        bubble_outbound_text="#e0e2e8",
        quote_bg="rgba(0, 0, 0, 0.35)",
        quote_bar="#5c4e45",
        quote_title="#d4a373",
        quote_text="#b0b5be",
        badge_bg="#5c4e45",
        badge_text="#ffffff",
        badge_muted_bg="#50555e",
        badge_muted_text="#ffffff",
        scrollbar_bg="#101418",
        scrollbar_handle="#2a2f36",
        scrollbar_handle_hover="#5c4e45",
        menu_bg="#1d2024",
        menu_text="#e0e2e8",
        menu_hover_bg="#5c4e45",
        menu_hover_text="#ffffff",
        status_bar_bg="#1d2024",
        status_bar_text="#919191",
        style_factory_name="Fusion",
        border_radius="4px",
    )


def resolve_natura_light_palette() -> ThemeColors:
    """Original Natura Light palette."""
    return ThemeColors(
        name=THEME_NATURA_LIGHT,
        display_name="Natura Light",
        is_dark=False,
        bg_window="#f9f2ee",
        bg_sidebar="#f0ece3",
        bg_chat="#f9f2ee",
        bg_header="#f0ece3",
        bg_input="#ffffff",
        bg_input_focus="#ffffff",
        bg_card="#f4efe6",
        bg_item_hover="#e8e3d8",
        bg_item_selected="#5c4e45",
        text_primary="#101418",
        text_secondary="#555555",
        text_muted="#777777",
        border="#bfbfbf",
        border_subtle="#dedede",
        accent="#5c4e45",
        accent_hover="#6a5a50",
        accent_pressed="#4a3e37",
        accent_text="#ffffff",
        bubble_inbound_bg="#ffffff",
        bubble_inbound_border="#d8d2c8",
        bubble_inbound_text="#101418",
        bubble_outbound_bg="#ebe1d7",
        bubble_outbound_border="#d5c7b8",
        bubble_outbound_text="#101418",
        quote_bg="rgba(0, 0, 0, 0.05)",
        quote_bar="#5c4e45",
        quote_title="#5c4e45",
        quote_text="#555555",
        badge_bg="#5c4e45",
        badge_text="#ffffff",
        badge_muted_bg="#8c929a",
        badge_muted_text="#ffffff",
        scrollbar_bg="#f9f2ee",
        scrollbar_handle="#c5bfb4",
        scrollbar_handle_hover="#5c4e45",
        menu_bg="#f9f2ee",
        menu_text="#101418",
        menu_hover_bg="#5c4e45",
        menu_hover_text="#ffffff",
        status_bar_bg="#f0ece3",
        status_bar_text="#5c4e45",
        style_factory_name="Fusion",
        border_radius="4px",
    )


def _mix(a: str, b: str, ratio: float) -> str:
    """Blend two hex colours and return the result as hex."""
    return blend_colors(hex_to_qcolor(a), hex_to_qcolor(b), ratio).name()


def make_theme(
    name: str,
    display_name: str,
    is_dark: bool,
    *,
    bg: str,
    surface: str,
    elevated: str,
    text: str,
    subtext: str,
    muted: str,
    border: str,
    accent: str,
    accent_text: str,
    accent2: str = "",
    out_tint: str = "",
    chat_bg: str = "",
    header_bg: str = "",
    menu_bg: str = "",
    input_bg: str = "",
    radius: str = "6px",
    variant: str = VARIANT_STANDARD,
    glow: str = "",
    mono: bool = False,
    uppercase_labels: bool = False,
    avatar_shape: str = "circle",
    badge_radius: str = "9px",
    bubble_radius: str = "",
    style_factory_name: str = "Fusion",
) -> ThemeColors:
    """Derive a full ThemeColors set from a compact palette spec.

    A palette only has to name its core colours; every surface, bubble, badge and
    scrollbar shade is blended from them so the themes stay internally consistent.
    """
    accent2 = accent2 or accent
    out_tint = out_tint or accent
    chat_bg = chat_bg or bg
    header_bg = header_bg or surface
    menu_bg = menu_bg or (_mix(surface, "#000000", 0.08) if is_dark else surface)
    input_bg = input_bg or (_mix(bg, "#000000", 0.30) if is_dark else _mix(bg, "#ffffff", 0.60))

    bubble_in_bg = elevated
    bubble_out_bg = _mix(surface if is_dark else bg, out_tint, 0.28 if is_dark else 0.20)

    return ThemeColors(
        name=name,
        display_name=display_name,
        is_dark=is_dark,
        bg_window=bg,
        bg_sidebar=surface,
        bg_chat=chat_bg,
        bg_header=header_bg,
        bg_input=input_bg,
        bg_input_focus=_mix(input_bg, accent, 0.10),
        bg_card=elevated,
        bg_item_hover=_mix(surface, text, 0.12),
        bg_item_selected=_mix(surface, accent, 0.28),
        text_primary=text,
        text_secondary=subtext,
        text_muted=muted,
        border=border,
        border_subtle=_mix(border, bg, 0.5),
        accent=accent,
        accent_hover=_mix(accent, "#ffffff", 0.18),
        accent_pressed=_mix(accent, "#000000", 0.20),
        accent_text=accent_text,
        bubble_inbound_bg=bubble_in_bg,
        bubble_inbound_border=_mix(bubble_in_bg, border, 0.6),
        bubble_inbound_text=text,
        bubble_outbound_bg=bubble_out_bg,
        bubble_outbound_border=_mix(bubble_out_bg, out_tint, 0.45),
        bubble_outbound_text=text,
        quote_bg="rgba(0, 0, 0, 0.35)" if is_dark else "rgba(0, 0, 0, 0.06)",
        quote_bar=accent,
        quote_title=accent2,
        quote_text=subtext,
        badge_bg=accent,
        badge_text=accent_text,
        badge_muted_bg=muted,
        badge_muted_text=bg,
        scrollbar_bg=chat_bg,
        scrollbar_handle=_mix(bg, text, 0.22),
        scrollbar_handle_hover=accent,
        menu_bg=menu_bg,
        menu_text=text,
        menu_hover_bg=accent,
        menu_hover_text=accent_text,
        status_bar_bg=header_bg,
        status_bar_text=subtext,
        style_factory_name=style_factory_name,
        border_radius=radius,
        font_family=MONO_FONT_FAMILY if mono else SANS_FONT_FAMILY,
        variant=variant,
        accent_alt=accent2,
        glow=glow,
        bubble_radius=bubble_radius,
        badge_radius=badge_radius,
        avatar_shape=avatar_shape,
        uppercase_labels=uppercase_labels,
        mono=mono,
        bg_item_selected_text=text,
    )


# Editor-inspired palettes, keyed by theme id. `group` only drives the menu layout.
_THEME_SPECS: dict = {
    # ── Catppuccin ──────────────────────────────────────────────────────────
    "catppuccin_mocha": dict(
        group="Catppuccin", display_name="Catppuccin Mocha", is_dark=True,
        bg="#1e1e2e", surface="#181825", elevated="#313244", chat_bg="#11111b",
        text="#cdd6f4", subtext="#bac2de", muted="#7f849c", border="#45475a",
        accent="#89b4fa", accent2="#cba6f7", out_tint="#a6e3a1", accent_text="#11111b",
        radius="8px",
    ),
    "catppuccin_macchiato": dict(
        group="Catppuccin", display_name="Catppuccin Macchiato", is_dark=True,
        bg="#24273a", surface="#1e2030", elevated="#363a4f", chat_bg="#181926",
        text="#cad3f5", subtext="#b8c0e0", muted="#8087a2", border="#494d64",
        accent="#8aadf4", accent2="#c6a0f6", out_tint="#a6da95", accent_text="#181926",
        radius="8px",
    ),
    "catppuccin_frappe": dict(
        group="Catppuccin", display_name="Catppuccin Frappé", is_dark=True,
        bg="#303446", surface="#292c3c", elevated="#414559", chat_bg="#232634",
        text="#c6d0f5", subtext="#b5bfe2", muted="#838ba7", border="#51576d",
        accent="#8caaee", accent2="#ca9ee6", out_tint="#a6d189", accent_text="#232634",
        radius="8px",
    ),
    "catppuccin_latte": dict(
        group="Catppuccin", display_name="Catppuccin Latte", is_dark=False,
        bg="#eff1f5", surface="#e6e9ef", elevated="#dce0e8", chat_bg="#eff1f5",
        text="#4c4f69", subtext="#5c5f77", muted="#8c8fa1", border="#bcc0cc",
        accent="#1e66f5", accent2="#8839ef", out_tint="#40a02b", accent_text="#eff1f5",
        radius="8px",
    ),

    # ── Tokyo Night ─────────────────────────────────────────────────────────
    "tokyo_night": dict(
        group="Tokyo Night", display_name="Tokyo Night", is_dark=True,
        bg="#1a1b26", surface="#16161e", elevated="#24283b", chat_bg="#16161e",
        text="#c0caf5", subtext="#a9b1d6", muted="#565f89", border="#2f3549",
        accent="#7aa2f7", accent2="#bb9af7", out_tint="#9ece6a", accent_text="#16161e",
        radius="6px",
    ),
    "tokyo_night_storm": dict(
        group="Tokyo Night", display_name="Tokyo Night Storm", is_dark=True,
        bg="#24283b", surface="#1f2335", elevated="#292e42", chat_bg="#1f2335",
        text="#c0caf5", subtext="#a9b1d6", muted="#565f89", border="#3b4261",
        accent="#7aa2f7", accent2="#bb9af7", out_tint="#9ece6a", accent_text="#1f2335",
        radius="6px",
    ),
    "tokyo_night_day": dict(
        group="Tokyo Night", display_name="Tokyo Night Day", is_dark=False,
        bg="#e1e2e7", surface="#d9dae3", elevated="#c4c8da", chat_bg="#e9e9ec",
        text="#3760bf", subtext="#4c5896", muted="#848cb5", border="#a1a6c5",
        accent="#2e7de9", accent2="#7847bd", out_tint="#587539", accent_text="#e9e9ec",
        radius="6px",
    ),

    # ── One ─────────────────────────────────────────────────────────────────
    "one_dark": dict(
        group="One", display_name="One Dark", is_dark=True,
        bg="#282c34", surface="#21252b", elevated="#2c313a", chat_bg="#21252b",
        text="#abb2bf", subtext="#9da5b4", muted="#5c6370", border="#3e4451",
        accent="#61afef", accent2="#c678dd", out_tint="#98c379", accent_text="#282c34",
        radius="5px",
    ),
    "one_light": dict(
        group="One", display_name="One Light", is_dark=False,
        bg="#fafafa", surface="#eaeaeb", elevated="#f0f0f1", chat_bg="#ffffff",
        text="#383a42", subtext="#4f525d", muted="#a0a1a7", border="#d3d3d4",
        accent="#4078f2", accent2="#a626a4", out_tint="#50a14f", accent_text="#ffffff",
        radius="5px",
    ),

    # ── Gruvbox ─────────────────────────────────────────────────────────────
    "gruvbox_dark": dict(
        group="Gruvbox", display_name="Gruvbox Dark", is_dark=True,
        bg="#282828", surface="#1d2021", elevated="#3c3836", chat_bg="#1d2021",
        text="#ebdbb2", subtext="#d5c4a1", muted="#928374", border="#504945",
        accent="#fabd2f", accent2="#fe8019", out_tint="#b8bb26", accent_text="#282828",
        radius="4px",
    ),
    "gruvbox_light": dict(
        group="Gruvbox", display_name="Gruvbox Light", is_dark=False,
        bg="#fbf1c7", surface="#f2e5bc", elevated="#ebdbb2", chat_bg="#fbf1c7",
        text="#3c3836", subtext="#504945", muted="#7c6f64", border="#d5c4a1",
        accent="#d65d0e", accent2="#af3a03", out_tint="#79740e", accent_text="#fbf1c7",
        radius="4px",
    ),

    # ── Rosé Pine ───────────────────────────────────────────────────────────
    "rose_pine": dict(
        group="Rosé Pine", display_name="Rosé Pine", is_dark=True,
        bg="#191724", surface="#1f1d2e", elevated="#26233a", chat_bg="#191724",
        text="#e0def4", subtext="#908caa", muted="#6e6a86", border="#403d52",
        accent="#ebbcba", accent2="#c4a7e7", out_tint="#31748f", accent_text="#191724",
        radius="7px",
    ),
    "rose_pine_moon": dict(
        group="Rosé Pine", display_name="Rosé Pine Moon", is_dark=True,
        bg="#232136", surface="#2a273f", elevated="#393552", chat_bg="#232136",
        text="#e0def4", subtext="#908caa", muted="#6e6a86", border="#44415a",
        accent="#ea9a97", accent2="#c4a7e7", out_tint="#3e8fb0", accent_text="#232136",
        radius="7px",
    ),
    "rose_pine_dawn": dict(
        group="Rosé Pine", display_name="Rosé Pine Dawn", is_dark=False,
        bg="#faf4ed", surface="#fffaf3", elevated="#f2e9e1", chat_bg="#faf4ed",
        text="#575279", subtext="#797593", muted="#9893a5", border="#dfdad9",
        accent="#d7827e", accent2="#907aa9", out_tint="#286983", accent_text="#faf4ed",
        radius="7px",
    ),

    # ── Ayu ─────────────────────────────────────────────────────────────────
    "ayu_dark": dict(
        group="Ayu", display_name="Ayu Dark", is_dark=True,
        bg="#0b0e14", surface="#0d1017", elevated="#131721", chat_bg="#0b0e14",
        text="#bfbdb6", subtext="#a2a4a8", muted="#565b66", border="#1b1f2b",
        accent="#e6b450", accent2="#59c2ff", out_tint="#7fd962", accent_text="#0b0e14",
        radius="5px",
    ),
    "ayu_mirage": dict(
        group="Ayu", display_name="Ayu Mirage", is_dark=True,
        bg="#1f2430", surface="#1a1f29", elevated="#242936", chat_bg="#1f2430",
        text="#cccac2", subtext="#b8b7ad", muted="#707a8c", border="#33415e",
        accent="#ffcc66", accent2="#73d0ff", out_tint="#87d96c", accent_text="#1f2430",
        radius="5px",
    ),
    "ayu_light": dict(
        group="Ayu", display_name="Ayu Light", is_dark=False,
        bg="#fcfcfc", surface="#f3f4f5", elevated="#eaeaeb", chat_bg="#ffffff",
        text="#5c6166", subtext="#6b7075", muted="#8a9199", border="#e0e0e1",
        accent="#ff9940", accent2="#399ee6", out_tint="#6cbf43", accent_text="#23272d",
        radius="5px",
    ),

    # ── Standalone classics ─────────────────────────────────────────────────
    "nord": dict(
        group="Editor Classics", display_name="Nord", is_dark=True,
        bg="#2e3440", surface="#292e39", elevated="#3b4252", chat_bg="#2e3440",
        text="#eceff4", subtext="#d8dee9", muted="#7b88a1", border="#434c5e",
        accent="#88c0d0", accent2="#81a1c1", out_tint="#a3be8c", accent_text="#2e3440",
        radius="6px",
    ),
    "dracula": dict(
        group="Editor Classics", display_name="Dracula", is_dark=True,
        bg="#282a36", surface="#21222c", elevated="#343746", chat_bg="#21222c",
        text="#f8f8f2", subtext="#bfbfd0", muted="#6272a4", border="#44475a",
        accent="#bd93f9", accent2="#ff79c6", out_tint="#50fa7b", accent_text="#282a36",
        radius="6px",
    ),
    "night_owl": dict(
        group="Editor Classics", display_name="Night Owl", is_dark=True,
        bg="#011627", surface="#01111d", elevated="#0b2942", chat_bg="#011627",
        text="#d6deeb", subtext="#a2aabc", muted="#637777", border="#1d3b53",
        accent="#82aaff", accent2="#c792ea", out_tint="#addb67", accent_text="#011627",
        radius="6px",
    ),
    "monokai": dict(
        group="Editor Classics", display_name="Monokai", is_dark=True,
        bg="#272822", surface="#1e1f1c", elevated="#34352f", chat_bg="#272822",
        text="#f8f8f2", subtext="#cfcfc2", muted="#75715e", border="#3e3d32",
        accent="#66d9ef", accent2="#f92672", out_tint="#a6e22e", accent_text="#272822",
        radius="4px",
    ),
    "solarized_dark": dict(
        group="Editor Classics", display_name="Solarized Dark", is_dark=True,
        bg="#002b36", surface="#073642", elevated="#0a4351", chat_bg="#002b36",
        text="#eee8d5", subtext="#93a1a1", muted="#657b83", border="#094b5a",
        accent="#268bd2", accent2="#2aa198", out_tint="#859900", accent_text="#002b36",
        radius="4px",
    ),
    "solarized_light": dict(
        group="Editor Classics", display_name="Solarized Light", is_dark=False,
        bg="#fdf6e3", surface="#eee8d5", elevated="#e4ddc8", chat_bg="#fdf6e3",
        text="#073642", subtext="#586e75", muted="#93a1a1", border="#ddd6c1",
        accent="#268bd2", accent2="#2aa198", out_tint="#859900", accent_text="#fdf6e3",
        radius="4px",
    ),
    "everforest_dark": dict(
        group="Editor Classics", display_name="Everforest Dark", is_dark=True,
        bg="#2d353b", surface="#272e33", elevated="#343f44", chat_bg="#2d353b",
        text="#d3c6aa", subtext="#9da9a0", muted="#859289", border="#3d484d",
        accent="#7fbbb3", accent2="#dbbc7f", out_tint="#a7c080", accent_text="#2d353b",
        radius="6px",
    ),
    "everforest_light": dict(
        group="Editor Classics", display_name="Everforest Light", is_dark=False,
        bg="#fdf6e3", surface="#f4f0d9", elevated="#efebd4", chat_bg="#fdf6e3",
        text="#5c6a72", subtext="#708089", muted="#939f91", border="#ddd8be",
        accent="#3a94c5", accent2="#df69ba", out_tint="#8da101", accent_text="#fdf6e3",
        radius="6px",
    ),
    "andromeda": dict(
        group="Editor Classics", display_name="Andromeda", is_dark=True,
        bg="#23262e", surface="#1e2025", elevated="#2b303b", chat_bg="#23262e",
        text="#d5ced9", subtext="#aca9b3", muted="#746f77", border="#3b4048",
        accent="#00e8c6", accent2="#c74ded", out_tint="#96e072", accent_text="#23262e",
        radius="6px",
    ),
    "sandcastle": dict(
        group="Editor Classics", display_name="Sandcastle", is_dark=True,
        bg="#282c34", surface="#23262d", elevated="#2f333d", chat_bg="#282c34",
        text="#fdf4c1", subtext="#d5c4a1", muted="#a89984", border="#3b3f4c",
        accent="#518189", accent2="#a07e3b", out_tint="#83a598", accent_text="#fdf4c1",
        radius="6px",
    ),

    # ── Cyberpunk family (re-shaped components, not just recoloured) ─────────
    "cyberpunk_2077": dict(
        group="Cyberpunk", display_name="Cyberpunk 2077", is_dark=True,
        bg="#0a0a10", surface="#0d0f18", elevated="#141826", chat_bg="#050609",
        text="#ecf6ff", subtext="#9fc4d6", muted="#5d7d8c", border="#173a45",
        accent="#fcee0a", accent2="#00f0ff", out_tint="#00f0ff", accent_text="#08080c",
        glow="#fcee0a", variant=VARIANT_CYBERPUNK, mono=True, uppercase_labels=True,
        avatar_shape="hex", radius="0px", badge_radius="0px",
    ),
    "synthwave_84": dict(
        group="Cyberpunk", display_name="Synthwave '84", is_dark=True,
        bg="#262335", surface="#241b2f", elevated="#2a2139", chat_bg="#1e1a2b",
        text="#f8f8f2", subtext="#c8c2dc", muted="#8b83a8", border="#463465",
        accent="#ff7edb", accent2="#36f9f6", out_tint="#72f1b8", accent_text="#1b192b",
        glow="#ff7edb", variant=VARIANT_CYBERPUNK, mono=True, uppercase_labels=True,
        avatar_shape="hex", radius="2px", badge_radius="2px",
    ),
    "monochrome_hud": dict(
        group="Cyberpunk", display_name="Monochrome HUD", is_dark=True,
        bg="#0a0a0a", surface="#0f0f0f", elevated="#1a1a1a", chat_bg="#050505",
        text="#f2f2f2", subtext="#b4b4b4", muted="#6e6e6e", border="#303030",
        accent="#ffffff", accent2="#c8c8c8", out_tint="#9a9a9a", accent_text="#050505",
        glow="#ffffff", variant=VARIANT_CYBERPUNK, mono=True, uppercase_labels=True,
        avatar_shape="hex", radius="0px", badge_radius="0px",
    ),
    "neon_matrix": dict(
        group="Cyberpunk", display_name="Neon Matrix", is_dark=True,
        bg="#050a06", surface="#071009", elevated="#0c1c11", chat_bg="#020602",
        text="#b6ffc4", subtext="#63d97e", muted="#2f6b3f", border="#10381d",
        accent="#00ff41", accent2="#39ff14", out_tint="#00ff41", accent_text="#021207",
        glow="#00ff41", variant=VARIANT_CYBERPUNK, mono=True, uppercase_labels=True,
        avatar_shape="hex", radius="0px", badge_radius="0px",
    ),
}


def _build_theme_groups():
    groups = [("Desktop", list(DESKTOP_THEMES))]
    index = {"Desktop": 0}
    for tid, spec in _THEME_SPECS.items():
        gname = spec.get("group", "Other")
        if gname not in index:
            index[gname] = len(groups)
            groups.append((gname, []))
        groups[index[gname]][1].append((tid, spec["display_name"]))
    return groups


THEME_GROUPS = _build_theme_groups()
AVAILABLE_THEMES = [entry for _, entries in THEME_GROUPS for entry in entries]


def resolve_spec_theme(theme_name: str) -> ThemeColors:
    spec = dict(_THEME_SPECS[theme_name])
    spec.pop("group", None)
    display_name = spec.pop("display_name")
    is_dark = spec.pop("is_dark")
    return make_theme(theme_name, display_name, is_dark, **spec)


def get_theme_colors(theme_name: str, app: QApplication = None) -> ThemeColors:
    name = (theme_name or "").lower().strip()
    if name in _THEME_SPECS:
        return resolve_spec_theme(name)
    if name in ("qt", "system", "default"):
        return resolve_qt_palette(app)
    elif name == "gtk3":
        return resolve_gtk3_palette()
    elif name == "gtk2":
        return resolve_gtk2_palette()
    elif name == "windows":
        return resolve_windows_palette()
    elif name == "natura_light":
        return resolve_natura_light_palette()
    else:  # Default natura_dark
        return resolve_natura_dark_palette()


def build_stylesheet(c: ThemeColors) -> str:
    """Generate comprehensive Qt Stylesheet based on theme color parameters."""
    is_win = (c.name == THEME_WINDOWS)
    btn_border = f"border: 1px solid {c.border};"
    if is_win:
        btn_border = f"border-top: 1px solid #ffffff; border-left: 1px solid #ffffff; border-right: 2px solid #404040; border-bottom: 2px solid #404040;"

    return f"""
/* WhatsQT Theme: {c.display_name} */

QMainWindow, QDialog, QWidget#centralWidget, QWidget#welcomePage {{
    background-color: {c.bg_window};
    color: {c.text_primary};
    font-family: {c.font_family};
    font-size: 10pt;
}}

/* Sidebar & Chat List */
QFrame#sidebarWidget {{
    background-color: {c.bg_sidebar};
    border-right: 1px solid {c.border};
}}

QListWidget#chatList, QListWidget {{
    background-color: {c.bg_sidebar};
    color: {c.text_primary};
    border: none;
    outline: none;
}}

QListWidget#chatList::item, QListWidget::item {{
    padding: 0px;
    border-bottom: 1px solid {c.border_subtle};
}}

QListWidget#chatList::item:hover, QListWidget::item:hover {{
    background-color: {c.bg_item_hover};
}}

QListWidget#chatList::item:selected, QListWidget::item:selected {{
    background-color: {c.bg_item_selected};
    color: {c.selected_text};
}}

/* Menu Bar & Menus */
QMenuBar {{
    background-color: {c.bg_header};
    color: {c.text_primary};
    border-bottom: 1px solid {c.border};
    font-weight: bold;
    padding: 2px;
}}

QMenuBar::item {{
    background: transparent;
    padding: 4px 10px;
    border-radius: {c.border_radius};
}}

QMenuBar::item:selected {{
    background-color: {c.accent};
    color: {c.accent_text};
}}

QMenu {{
    background-color: {c.menu_bg};
    color: {c.menu_text};
    border: 1px solid {c.border};
    padding: 4px;
    border-radius: {c.border_radius};
}}

QMenu::item {{
    padding: 6px 24px 6px 12px;
    border-radius: {c.border_radius};
}}

QMenu::item:selected {{
    background-color: {c.menu_hover_bg};
    color: {c.menu_hover_text};
}}

QMenu::separator {{
    height: 1px;
    background: {c.border_subtle};
    margin: 4px 8px;
}}

/* Status Bar */
QStatusBar {{
    background-color: {c.status_bar_bg};
    color: {c.status_bar_text};
    border-top: 1px solid {c.border};
    font-size: 9pt;
}}

QStatusBar::item {{
    border: none;
}}

/* Splitters */
QSplitter::handle {{
    background-color: {c.border};
}}
QSplitter::handle:horizontal {{
    width: 2px;
}}
QSplitter::handle:vertical {{
    height: 2px;
}}

/* Text Inputs */
QLineEdit, QTextEdit, QPlainTextEdit {{
    background-color: {c.bg_input};
    color: {c.text_primary};
    border: 1px solid {c.border};
    border-radius: {c.border_radius};
    padding: 6px 10px;
    selection-background-color: {c.accent};
    selection-color: {c.accent_text};
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
    border: 1px solid {c.accent};
    background-color: {c.bg_input_focus};
}}

/* Standard Buttons */
QPushButton {{
    background-color: {c.bg_card};
    color: {c.text_primary};
    {btn_border}
    border-radius: {c.border_radius};
    padding: 6px 14px;
    font-weight: 500;
}}

QPushButton:hover {{
    background-color: {c.bg_item_hover};
    border-color: {c.accent};
}}

QPushButton:pressed {{
    background-color: {c.accent_pressed};
    color: {c.accent_text};
}}

QPushButton:disabled {{
    background-color: {c.bg_input};
    color: {c.text_muted};
    border-color: {c.border_subtle};
}}

/* Primary Accent Buttons */
QPushButton#primaryButton {{
    background-color: {c.accent};
    color: {c.accent_text};
    border: 1px solid {c.accent_hover};
    border-radius: {c.border_radius};
    font-weight: bold;
}}

QPushButton#primaryButton:hover {{
    background-color: {c.accent_hover};
}}

QPushButton#primaryButton:pressed {{
    background-color: {c.accent_pressed};
}}

/* Filter Segmented Buttons */
QPushButton#filterBtn {{
    background-color: {c.bg_input};
    color: {c.text_secondary};
    border: 1px solid {c.border_subtle};
    border-radius: {c.border_radius};
    padding: 5px 0px;
    font-size: 8.5pt;
    font-weight: 600;
    min-height: 24px;
}}

QPushButton#filterBtn:hover {{
    background-color: {c.bg_item_hover};
    color: {c.text_primary};
    border-color: {c.border};
}}

QPushButton#filterBtnActive {{
    background-color: {c.accent};
    color: {c.accent_text};
    border: 1px solid {c.accent_hover};
    border-radius: {c.border_radius};
    padding: 5px 0px;
    font-size: 8.5pt;
    font-weight: bold;
    min-height: 24px;
}}

QPushButton#filterBtnActive:hover {{
    background-color: {c.accent_hover};
}}

/* Action Icon Buttons */
QPushButton#iconButton {{
    background-color: {c.bg_card};
    border: 1px solid {c.border_subtle};
    border-radius: {c.border_radius};
    padding: 4px;
}}

QPushButton#iconButton:hover {{
    background-color: {c.bg_item_hover};
    border-color: {c.accent};
}}

QPushButton#sendButton {{
    background-color: {c.accent};
    border: 1px solid {c.accent_hover};
    border-radius: {c.border_radius};
    padding: 4px;
}}

QPushButton#sendButton:hover {{
    background-color: {c.accent_hover};
}}

QPushButton#sendButton:pressed {{
    background-color: {c.accent_pressed};
}}

/* Chat Header & Input Frame */
QFrame#chatHeader {{
    background-color: {c.bg_header};
    border-bottom: 1px solid {c.border};
    min-height: 52px;
}}

QFrame#inputFrame {{
    background-color: {c.bg_header};
    border-top: 1px solid {c.border};
}}

QFrame#replyBanner {{
    background-color: {c.bg_header};
    border-top: 1px solid {c.border_subtle};
    border-left: 4px solid {c.accent};
    padding: 4px;
}}

/* Chat View Scroll Area & Container */
QScrollArea#chatScrollArea, QWidget#messagesContainer {{
    background-color: {c.bg_chat};
    border: none;
}}

/* Tab Widget */
QTabWidget::pane {{
    border: 1px solid {c.border};
    background-color: {c.bg_card};
    border-radius: {c.border_radius};
}}

QTabBar::tab {{
    background-color: {c.bg_window};
    color: {c.text_secondary};
    border: 1px solid {c.border_subtle};
    border-bottom: none;
    padding: 6px 14px;
    margin-right: 2px;
    border-top-left-radius: {c.border_radius};
    border-top-right-radius: {c.border_radius};
}}

QTabBar::tab:selected {{
    background-color: {c.bg_card};
    color: {c.text_primary};
    border-color: {c.border};
    border-bottom: 2px solid {c.accent};
    font-weight: bold;
}}

QTabBar::tab:hover:!selected {{
    background-color: {c.bg_item_hover};
    color: {c.text_primary};
}}

/* Group Boxes */
QGroupBox {{
    font-weight: bold;
    border: 1px solid {c.border};
    border-radius: {c.border_radius};
    margin-top: 8px;
    padding-top: 12px;
    color: {c.text_primary};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 5px;
    left: 10px;
    color: {c.text_primary};
}}

/* Combo Boxes & Checkboxes */
QComboBox {{
    background-color: {c.bg_input};
    color: {c.text_primary};
    border: 1px solid {c.border};
    border-radius: {c.border_radius};
    padding: 5px 10px;
}}

QComboBox:focus {{
    border-color: {c.accent};
}}

QComboBox::drop-down {{
    border: none;
    width: 20px;
}}

QComboBox QAbstractItemView {{
    background-color: {c.menu_bg};
    color: {c.menu_text};
    selection-background-color: {c.accent};
    selection-color: {c.accent_text};
    border: 1px solid {c.border};
}}

QCheckBox, QRadioButton {{
    color: {c.text_primary};
    spacing: 8px;
}}

/* Scroll Bars */
QScrollBar:vertical {{
    background: {c.scrollbar_bg};
    width: 8px;
    margin: 0px;
}}

QScrollBar::handle:vertical {{
    background: {c.scrollbar_handle};
    min-height: 20px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover {{
    background: {c.scrollbar_handle_hover};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    background: {c.scrollbar_bg};
    height: 8px;
    margin: 0px;
}}

QScrollBar::handle:horizontal {{
    background: {c.scrollbar_handle};
    min-width: 20px;
    border-radius: 4px;
}}

QScrollBar::handle:horizontal:hover {{
    background: {c.scrollbar_handle_hover};
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

/* Progress Bars */
QProgressBar {{
    background-color: {c.bg_input};
    border: 1px solid {c.border_subtle};
    border-radius: {c.border_radius};
    text-align: center;
}}

QProgressBar::chunk {{
    background-color: {c.accent};
    border-radius: 2px;
}}

/* Tooltips */
QToolTip, QBalloonTip {{
    background-color: {c.bg_card};
    color: {c.text_primary};
    border: 1px solid {c.border};
    padding: 6px 10px;
    border-radius: {c.border_radius};
    font-size: 9pt;
}}

/* Named Label Helpers */
QLabel#sectionHeader {{
    color: {c.text_primary};
    font-weight: bold;
    font-size: 11pt;
    padding: 4px 0px;
}}

QLabel#mutedLabel {{
    color: {c.text_muted};
    font-size: 9pt;
}}

QLabel#badgeLabel {{
    background-color: {c.badge_bg};
    color: {c.badge_text};
    font-weight: bold;
    font-size: 8pt;
    border-radius: {c.badge_radius};
    padding: 2px 6px;
}}
""" + (_cyberpunk_overrides(c) if c.is_cyberpunk else "")


def _cyberpunk_overrides(c: ThemeColors) -> str:
    """Re-shape the widgets for the neon skins: hard corners, outlines, mono caps."""
    glow = c.glow_color
    alt = c.alt_accent
    r = c.border_radius
    return f"""
/* ── Cyberpunk component overrides ── */

QMainWindow, QDialog, QWidget#centralWidget, QWidget#welcomePage {{
    font-family: {c.font_family};
    font-size: 9.5pt;
}}

QMenuBar {{
    background-color: {c.bg_header};
    border-bottom: 1px solid {alt};
    font-size: 8.5pt;
}}

QMenuBar::item {{
    border-radius: {r};
    padding: 4px 12px;
}}

QMenu {{
    border: 1px solid {alt};
    border-radius: {r};
    padding: 2px;
}}

QMenu::item {{
    border-radius: {r};
    padding: 6px 22px 6px 14px;
    border-left: 3px solid transparent;
}}

QMenu::item:selected {{
    border-left: 3px solid {glow};
    background-color: {_mix(c.menu_bg, c.accent, 0.35)};
    color: {c.text_primary};
}}

/* Sidebar / chat list — neon rail on the active row */
QFrame#sidebarWidget {{
    border-right: 1px solid {alt};
}}

QListWidget#chatList::item, QListWidget::item {{
    border-left: 3px solid transparent;
    border-bottom: 1px solid {c.border_subtle};
}}

QListWidget#chatList::item:hover, QListWidget::item:hover {{
    border-left: 3px solid {_mix(c.bg_item_hover, glow, 0.5)};
}}

QListWidget#chatList::item:selected, QListWidget::item:selected {{
    border-left: 3px solid {glow};
    background-color: {c.bg_item_selected};
    color: {c.text_primary};
}}

/* Buttons: outlined, uppercase, fill on press */
QPushButton {{
    background-color: transparent;
    border: 1px solid {c.border};
    border-radius: {r};
    color: {c.text_secondary};
    font-weight: bold;
    font-size: 8pt;
    padding: 6px 14px;
}}

QPushButton:hover {{
    border: 1px solid {glow};
    color: {glow};
    background-color: {_mix(c.bg_card, glow, 0.08)};
}}

QPushButton:pressed {{
    background-color: {c.accent};
    color: {c.accent_text};
    border: 1px solid {c.accent};
}}

QPushButton:disabled {{
    border: 1px dashed {c.border_subtle};
    color: {c.text_muted};
    background-color: transparent;
}}

QPushButton#primaryButton, QPushButton#filterBtnActive {{
    background-color: {c.accent};
    color: {c.accent_text};
    border: 1px solid {glow};
    border-radius: {r};
}}

QPushButton#primaryButton:hover, QPushButton#filterBtnActive:hover {{
    background-color: {glow};
    color: {c.accent_text};
}}

QPushButton#filterBtn, QPushButton#iconButton {{
    border-radius: {r};
    background-color: transparent;
}}

QPushButton#sendButton {{
    background-color: {c.accent};
    color: {c.accent_text};
    border: 1px solid {glow};
    border-radius: {r};
}}

QPushButton#sendButton:hover {{
    background-color: {glow};
    color: {c.accent_text};
}}

/* Inputs: terminal-style fields */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox {{
    border: 1px solid {c.border};
    border-radius: {r};
    font-family: {c.font_family};
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{
    border: 1px solid {glow};
    background-color: {_mix(c.bg_input, glow, 0.06)};
}}

/* Frames: neon rules instead of hairlines */
QFrame#chatHeader {{
    background-color: {c.bg_header};
    border-bottom: 2px solid {alt};
}}

QFrame#inputFrame {{
    background-color: {c.bg_header};
    border-top: 2px solid {alt};
}}

QFrame#replyBanner {{
    border-left: 4px solid {glow};
    border-top: 1px solid {c.border_subtle};
}}

/* Tabs & group boxes */
QTabBar::tab {{
    border-radius: 0px;
    font-size: 8pt;
    font-weight: bold;
}}

QTabBar::tab:selected {{
    border-bottom: 2px solid {glow};
    color: {glow};
}}

QTabWidget::pane, QGroupBox {{
    border: 1px solid {c.border};
    border-radius: {r};
}}

QGroupBox::title {{
    color: {alt};
    font-size: 8.5pt;
}}

/* Scrollbars: thin neon rails */
QScrollBar:vertical, QScrollBar:horizontal {{
    background: {c.scrollbar_bg};
}}

QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
    background: {_mix(c.scrollbar_handle, alt, 0.4)};
    border-radius: 0px;
}}

QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{
    background: {glow};
}}

/* Status bar & badges */
QStatusBar {{
    border-top: 1px solid {alt};
    font-size: 8pt;
}}

QProgressBar {{
    border: 1px solid {c.border};
    border-radius: {r};
}}

QProgressBar::chunk {{
    background-color: {glow};
    border-radius: 0px;
}}

QLabel#badgeLabel {{
    border: 1px solid {glow};
    border-radius: {c.badge_radius};
}}

QLabel#sectionHeader {{
    color: {alt};
}}

QToolTip {{
    border: 1px solid {alt};
    border-radius: {r};
    font-family: {c.font_family};
}}

QCheckBox::indicator, QRadioButton::indicator {{
    width: 13px;
    height: 13px;
    border: 1px solid {c.border};
    background-color: {c.bg_input};
}}

QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
    background-color: {glow};
    border: 1px solid {glow};
}}

QSplitter::handle {{
    background-color: {_mix(c.border, alt, 0.4)};
}}
"""


# Global active theme state
_CURRENT_THEME: ThemeColors = resolve_natura_dark_palette()


def current_theme() -> ThemeColors:
    global _CURRENT_THEME
    return _CURRENT_THEME


class _ThemeProxy:
    """Backwards-compatible Theme object for custom painting."""
    def __getattr__(self, name: str):
        c = current_theme()
        mapping = {
            "BG_WINDOW": hex_to_qcolor(c.bg_window),
            "BG_SIDEBAR": hex_to_qcolor(c.bg_sidebar),
            "BG_CHAT": hex_to_qcolor(c.bg_chat),
            "BG_ITEM_HOVER": hex_to_qcolor(c.bg_item_hover),
            "BG_ITEM_SELECTED": hex_to_qcolor(c.bg_item_selected),
            "TEXT_PRIMARY": hex_to_qcolor(c.text_primary),
            "TEXT_SECONDARY": hex_to_qcolor(c.text_secondary),
            "TEXT_MUTED": hex_to_qcolor(c.text_muted),
            "BUBBLE_INBOUND_BG": hex_to_qcolor(c.bubble_inbound_bg),
            "BUBBLE_INBOUND_BORDER": hex_to_qcolor(c.bubble_inbound_border),
            "BUBBLE_INBOUND_TEXT": hex_to_qcolor(c.bubble_inbound_text),
            "BUBBLE_OUTBOUND_BG": hex_to_qcolor(c.bubble_outbound_bg),
            "BUBBLE_OUTBOUND_BORDER": hex_to_qcolor(c.bubble_outbound_border),
            "BUBBLE_OUTBOUND_TEXT": hex_to_qcolor(c.bubble_outbound_text),
            "ACCENT": hex_to_qcolor(c.accent),
            "ACCENT_ALT": hex_to_qcolor(c.alt_accent),
            "GLOW": hex_to_qcolor(c.glow_color),
            "BORDER_COLOR": hex_to_qcolor(c.border),
            "BORDER_SUBTLE": hex_to_qcolor(c.border_subtle),
        }
        if name in mapping:
            return mapping[name]
        raise AttributeError(f"Theme has no attribute {name}")


Theme = _ThemeProxy()


def apply_caps_font(widget, *, point_size: float = 0, bold: bool = True, spacing: float = 1.5):
    """Uppercase, tracked type on cyberpunk skins; plain type everywhere else.

    Qt stylesheets support neither text-transform nor letter-spacing, so the
    HUD lettering has to be done at the QFont level.
    """
    if widget is None:
        return
    c = current_theme()
    base = QApplication.font() if QApplication.instance() else widget.font()
    font = QFont(base)
    if point_size:
        font.setPointSizeF(point_size)
    if c.uppercase_labels:
        font.setCapitalization(QFont.Capitalization.AllUppercase)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
        font.setBold(bold)
    widget.setFont(font)


def apply_glow(widget, colour: str = "", radius: int = 18, strength: int = 200):
    """Give a widget a neon halo on cyberpunk themes; clear it on every other theme.

    Qt stylesheets have no box-shadow, so the glow is a drop shadow with no offset.
    """
    from PyQt6.QtWidgets import QGraphicsDropShadowEffect

    if widget is None:
        return
    c = current_theme()
    if not c.is_cyberpunk:
        if isinstance(widget.graphicsEffect(), QGraphicsDropShadowEffect):
            widget.setGraphicsEffect(None)
        return

    glow = QColor(colour or c.glow_color)
    glow.setAlpha(max(0, min(255, strength)))
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(radius)
    effect.setOffset(0, 0)
    effect.setColor(glow)
    widget.setGraphicsEffect(effect)


def apply_theme(app: QApplication, theme_name: str = "qt") -> ThemeColors:
    """Apply the selected theme to the QApplication instance."""
    global _CURRENT_THEME
    if not app:
        app = QApplication.instance()
        if not app:
            return _CURRENT_THEME

    colors = get_theme_colors(theme_name, app)
    _CURRENT_THEME = colors

    # 1. Apply QStyle
    target_style = colors.style_factory_name
    if target_style in QStyleFactory.keys():
        app.setStyle(QStyleFactory.create(target_style))
    elif "Fusion" in QStyleFactory.keys():
        app.setStyle(QStyleFactory.create("Fusion"))

    # 2. Apply QFont
    if colors.mono:
        font = QFont("JetBrains Mono", 10)
        font.setFamilies([
            "JetBrains Mono", "Fira Code", "Fira Mono", "DejaVu Sans Mono",
            "Noto Sans Mono", "Noto Sans Sinhala", "Noto Color Emoji", "monospace"
        ])
    else:
        font = QFont("Fira Sans", 10)
        font.setFamilies([
            "Fira Sans", "Noto Sans Sinhala", "Noto Sans", "DejaVu Sans",
            "Segoe UI", "Noto Color Emoji", "sans-serif"
        ])
    app.setFont(font)

    # 3. Apply QPalette
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, hex_to_qcolor(colors.bg_window))
    pal.setColor(QPalette.ColorRole.WindowText, hex_to_qcolor(colors.text_primary))
    pal.setColor(QPalette.ColorRole.Base, hex_to_qcolor(colors.bg_input))
    pal.setColor(QPalette.ColorRole.AlternateBase, hex_to_qcolor(colors.bg_card))
    pal.setColor(QPalette.ColorRole.ToolTipBase, hex_to_qcolor(colors.bg_card))
    pal.setColor(QPalette.ColorRole.ToolTipText, hex_to_qcolor(colors.text_primary))
    pal.setColor(QPalette.ColorRole.Text, hex_to_qcolor(colors.text_primary))
    pal.setColor(QPalette.ColorRole.Button, hex_to_qcolor(colors.bg_card))
    pal.setColor(QPalette.ColorRole.ButtonText, hex_to_qcolor(colors.text_primary))
    pal.setColor(QPalette.ColorRole.Highlight, hex_to_qcolor(colors.accent))
    pal.setColor(QPalette.ColorRole.HighlightedText, hex_to_qcolor(colors.accent_text))
    pal.setColor(QPalette.ColorRole.Mid, hex_to_qcolor(colors.border))
    pal.setColor(QPalette.ColorRole.Dark, hex_to_qcolor(colors.border))
    app.setPalette(pal)

    # 4. Generate & apply comprehensive stylesheet
    qss = build_stylesheet(colors)
    app.setStyleSheet(qss)

    return colors
