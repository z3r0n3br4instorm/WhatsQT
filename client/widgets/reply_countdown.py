"""
Countdown panel shown while Auto Reply Mode holds a chat open.

Auto Reply waits out a rolling window before answering, so that a burst of
messages gets one reply instead of several. This is the visible half of that
wait: a progress bar that empties as the deadline approaches, and resets
whenever a new message restarts the window.

One panel serves every chat. When several chats are waiting it shows the one
that will fire first and notes how many others are queued behind it.
"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout,
)

TITLE = "Calling agent to send a reply"


class ReplyCountdown(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Auto Reply")
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        # Never block the app: the reply is drafted in the background and the
        # user must stay free to keep reading and typing.
        self.setModal(False)
        self.setFixedWidth(360)

        # chat_id -> {"name": str, "total": int, "remaining": int}
        self._pending = {}

        self._build_ui()

    # -- ui ----------------------------------------------------------------

    def _build_ui(self):
        from client.theme import current_theme
        theme = current_theme()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)

        self.title_lbl = QLabel(TITLE)
        self.title_lbl.setStyleSheet(
            f"color: {theme.text_primary}; font-weight: bold; font-size: 10.5pt;"
        )
        outer.addWidget(self.title_lbl)

        self.chat_lbl = QLabel("")
        self.chat_lbl.setWordWrap(True)
        self.chat_lbl.setStyleSheet(f"color: {theme.text_secondary}; font-size: 9pt;")
        outer.addWidget(self.chat_lbl)

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setStyleSheet(
            f"QProgressBar {{ background-color: {theme.bg_input}; border: 1px solid {theme.border}; "
            f"border-radius: {theme.border_radius}; }}"
            f"QProgressBar::chunk {{ background-color: {theme.accent}; border-radius: {theme.border_radius}; }}"
        )
        outer.addWidget(self.bar)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)

        self.hint_lbl = QLabel("Waiting for more messages")
        self.hint_lbl.setStyleSheet(f"color: {theme.text_muted}; font-size: 8.5pt;")
        row.addWidget(self.hint_lbl)
        row.addStretch()

        self.secs_lbl = QLabel("")
        self.secs_lbl.setStyleSheet(
            f"color: {theme.text_primary}; font-weight: bold; font-size: 10pt;"
        )
        row.addWidget(self.secs_lbl)
        outer.addLayout(row)

        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet(f"color: {theme.border_subtle};")
        outer.addWidget(line)

        self.queue_lbl = QLabel("")
        self.queue_lbl.setStyleSheet(f"color: {theme.text_muted}; font-size: 8.5pt;")
        outer.addWidget(self.queue_lbl)

    def _place(self):
        """Bottom-right of the parent window, so it never covers the chat."""
        parent = self.parentWidget()
        if not parent:
            return
        geo = parent.frameGeometry()
        self.adjustSize()
        self.move(
            geo.right() - self.width() - 28,
            geo.bottom() - self.height() - 28,
        )

    # -- engine signals ----------------------------------------------------

    def start(self, chat_id: str, chat_name: str, total_ms: int):
        """Window opened or restarted for a chat."""
        entry = self._pending.setdefault(chat_id, {})
        entry["name"] = chat_name or "Chat"
        entry["total"] = max(1, int(total_ms))
        entry["remaining"] = max(1, int(total_ms))

        first_show = not self.isVisible()
        self._render()
        if first_show:
            self.show()
            self._place()
        elif not self.isVisible():
            self.show()

    def tick(self, chat_id: str, remaining_ms: int):
        entry = self._pending.get(chat_id)
        if not entry:
            return
        entry["remaining"] = max(0, int(remaining_ms))
        self._render()

    def end(self, chat_id: str):
        self._pending.pop(chat_id, None)
        if self._pending:
            self._render()
        else:
            self.hide()

    def clear(self):
        self._pending.clear()
        self.hide()

    # -- rendering ---------------------------------------------------------

    def _render(self):
        if not self._pending:
            return

        # Show whichever chat fires next.
        chat_id, entry = min(
            self._pending.items(), key=lambda kv: kv[1].get("remaining", 0)
        )
        total = max(1, entry.get("total", 1))
        remaining = max(0, min(entry.get("remaining", 0), total))

        self.chat_lbl.setText(f"Replying to <b>{entry.get('name', 'Chat')}</b>")
        # Counts backwards: the bar empties as the deadline approaches.
        self.bar.setRange(0, total)
        self.bar.setValue(remaining)
        # Round up so a live countdown never sits on "0s" while still waiting.
        self.secs_lbl.setText(f"{(remaining + 999) // 1000}s")

        others = len(self._pending) - 1
        if others > 0:
            self.queue_lbl.setText(
                f"{others} other chat{'s' if others != 1 else ''} also waiting"
            )
            self.queue_lbl.show()
        else:
            self.queue_lbl.hide()

    # -- behaviour ---------------------------------------------------------

    def closeEvent(self, event):
        """
        Closing only dismisses the panel. The pending replies are the engine's
        business, so hide instead of destroying and let it reopen us.
        """
        self._pending.clear()
        event.accept()
