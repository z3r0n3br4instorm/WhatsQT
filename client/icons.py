"""
Vector SVG Icon helper for WhatsQT.
Renders scalable SVG icons directly into QIcon / QPixmap.
"""

from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor
from PyQt6.QtCore import Qt, QSize, QByteArray
from PyQt6.QtSvg import QSvgRenderer

SVG_PAPERCLIP = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
  <path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l7.88-7.88"/>
</svg>
"""

SVG_SEND = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
  <line x1="22" y1="2" x2="11" y2="13"></line>
  <polygon points="22 2 15 22 11 13 2 9 22 2"></polygon>
</svg>
"""

SVG_STICKER = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
  <polyline points="14 2 14 8 20 8"></polyline>
  <circle cx="9" cy="13" r="1" fill="{color}"></circle>
  <circle cx="15" cy="13" r="1" fill="{color}"></circle>
  <path d="M9.5 17c.5.5 1.5 1 2.5 1s2-.5 2.5-1"></path>
</svg>
"""

SVG_EMOJI = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <circle cx="12" cy="12" r="10"></circle>
  <path d="M8 14s1.5 2 4 2 4-2 4-2"></path>
  <line x1="9" y1="9" x2="9.01" y2="9" stroke-width="2.5"></line>
  <line x1="15" y1="9" x2="15.01" y2="9" stroke-width="2.5"></line>
</svg>
"""

SVG_STAR = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{color}" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon>
</svg>
"""

SVG_MIC = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"></path>
  <path d="M19 10v2a7 7 0 0 1-14 0v-2"></path>
  <line x1="12" y1="19" x2="12" y2="23"></line>
  <line x1="8" y1="23" x2="16" y2="23"></line>
</svg>
"""

SVG_FORWARD = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
  <polyline points="15 14 20 9 15 4"></polyline>
  <path d="M4 20v-7a4 4 0 0 1 4-4h12"></path>
</svg>
"""

SVG_REPLY = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
  <polyline points="9 14 4 9 9 4"></polyline>
  <path d="M20 20v-7a4 4 0 0 0-4-4H4"></path>
</svg>
"""

SVG_PLAY = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{color}" stroke="{color}" stroke-width="1" stroke-linecap="round" stroke-linejoin="round">
  <polygon points="5 3 19 12 5 21 5 3"></polygon>
</svg>
"""

SVG_PAUSE = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{color}" stroke="{color}" stroke-width="1" stroke-linecap="round" stroke-linejoin="round">
  <rect x="6" y="4" width="4" height="16"></rect>
  <rect x="14" y="4" width="4" height="16"></rect>
</svg>
"""

SVG_REFRESH = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <polyline points="23 4 23 10 17 10"></polyline>
  <polyline points="1 20 1 14 7 14"></polyline>
  <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"></path>
</svg>
"""

SVG_BELL = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"></path>
  <path d="M13.73 21a2 2 0 0 1-3.46 0"></path>
</svg>
"""

SVG_BELL_OFF = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <path d="M13.73 21a2 2 0 0 1-3.46 0"></path>
  <path d="M18.63 13A17.89 17.89 0 0 1 18 8"></path>
  <path d="M6.26 6.26A5.86 5.86 0 0 0 6 8c0 7-3 9-3 9h14"></path>
  <path d="M18 8a6 6 0 0 0-9.33-5"></path>
  <line x1="1" y1="1" x2="23" y2="23"></line>
</svg>
"""

SVG_VOLUME_MUTE = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <path d="M11 5 6 9H2v6h4l5 4V5z"></path>
  <line x1="23" y1="9" x2="17" y2="15"></line>
  <line x1="17" y1="9" x2="23" y2="15"></line>
</svg>
"""

def render_svg_pixmap(svg_template: str, color: str = "#ffffff", size: int = 24) -> QPixmap:
    svg_str = svg_template.replace("{color}", color).strip()
    byte_array = QByteArray(svg_str.encode("utf-8"))
    renderer = QSvgRenderer(byte_array)
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    return pix

def get_icon(svg_template: str, color: str = "#e0e2e8", hover_color: str = "#ffffff", size: int = 22) -> QIcon:
    icon = QIcon()
    pix_normal = render_svg_pixmap(svg_template, color, size)
    pix_active = render_svg_pixmap(svg_template, hover_color, size)
    icon.addPixmap(pix_normal, QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(pix_active, QIcon.Mode.Active, QIcon.State.Off)
    icon.addPixmap(pix_active, QIcon.Mode.Selected, QIcon.State.Off)
    return icon
