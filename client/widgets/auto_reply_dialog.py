"""
Auto Reply Mode configuration dialog for WhatsQT.

Lets the user arm automatic replies, choose which contacts and groups they
apply to, point at the .txt chat history that teaches the agent their voice,
and watch what the engine is doing in real time.
"""

import os
import subprocess
from datetime import datetime

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QCheckBox, QGroupBox, QRadioButton, QListWidget,
    QListWidgetItem, QSpinBox, QPlainTextEdit, QTextEdit, QTabWidget,
    QFileDialog, QMessageBox, QWidget, QButtonGroup
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal

from client.config import (
    config, SCOPE_ALL, SCOPE_CONTACTS, SCOPE_GROUPS, SCOPE_SELECTED,
    DEFAULT_AGY_MODEL,
)
from client import auto_reply as ar
from client.utils import safe_extract_user, display_name
from client.theme import current_theme

GROUP_BOX_STYLE = ""

LEVEL_COLOURS = {
    "info": "#8c929a",
    "ok": "#4caf50",
    "warn": "#ff9800",
    "error": "#ef5350",
}


class ModelListWorker(QThread):
    """Queries `agy models` without blocking the dialog."""
    loaded = pyqtSignal(list)

    def run(self):
        try:
            self.loaded.emit(ar.list_agy_models())
        except Exception:
            self.loaded.emit([])


class DryRunWorker(QThread):
    """Generates a sample reply without sending anything."""
    done = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, incoming: str, parent=None):
        super().__init__(parent)
        self.incoming = incoming

    def run(self):
        try:
            skill = ar.read_skill_body()
            if not skill:
                raise RuntimeError("No style SKILL generated yet")
            transcript = f"[Them] {self.incoming}"
            prompt = ar.build_reply_prompt(
                "Dry run", False, transcript, self.incoming, skill
            )
            raw = ar.run_agy(prompt)
            reply = ar.sanitise_reply(raw, config.auto_reply_max_chars)
            self.done.emit(reply or "(the agent chose to stay silent for this one)")
        except Exception as e:
            self.failed.emit(str(e))


class AutoReplyDialog(QDialog):
    def __init__(self, engine, chats: list = None, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.chats = chats or []
        self._build_worker = None
        self._models_worker = None
        self._dry_worker = None

        self.setWindowTitle("Auto Reply Mode")
        self.resize(620, 620)
        self._init_ui()
        self._load_values()
        self._refresh_status()
        self._load_models_async()

        self.engine.activity.connect(self._append_log)

    # ------------------------------------------------------------------ UI

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        from client.theme import current_theme
        theme = current_theme()

        header = QLabel("Auto Reply Mode")
        header.setStyleSheet(f"font-size: 14pt; font-weight: bold; color: {theme.accent};")
        layout.addWidget(header)

        sub = QLabel(
            "Replies are drafted locally by Google Antigravity (agy) in your own "
            "texting style, then sent from your WhatsApp account."
        )
        sub.setWordWrap(True)
        sub.setStyleSheet(f"color: {theme.text_secondary}; font-size: 9pt;")
        layout.addWidget(sub)

        self.enable_cb = QCheckBox("Enable Auto Reply Mode")
        self.enable_cb.setStyleSheet("font-weight: bold;")
        self.enable_cb.toggled.connect(self._refresh_status)
        layout.addWidget(self.enable_cb)

        self.status_lbl = QLabel("")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setStyleSheet("font-size: 9pt;")
        layout.addWidget(self.status_lbl)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_targets_tab(), "Who")
        self.tabs.addTab(self._build_style_tab(), "Style")
        self.tabs.addTab(self._build_engine_tab(), "Engine")
        self.tabs.addTab(self._build_activity_tab(), "Activity")
        layout.addWidget(self.tabs, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.cancel_btn)
        self.save_btn = QPushButton("Save")
        self.save_btn.setObjectName("primaryButton")
        self.save_btn.clicked.connect(self._save)
        btn_row.addWidget(self.save_btn)
        layout.addLayout(btn_row)

    def _build_targets_tab(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(10)

        scope_group = QGroupBox("Reply automatically to")
        scope_group.setStyleSheet(GROUP_BOX_STYLE)
        sv = QVBoxLayout(scope_group)

        self.scope_buttons = QButtonGroup(self)
        self.rb_selected = QRadioButton("Only the chats I tick below")
        self.rb_contacts = QRadioButton("Every contact (one-to-one chats only)")
        self.rb_groups = QRadioButton("Every group only")
        self.rb_all = QRadioButton("Everything - all contacts and all groups")
        for rb, scope in (
            (self.rb_selected, SCOPE_SELECTED),
            (self.rb_contacts, SCOPE_CONTACTS),
            (self.rb_groups, SCOPE_GROUPS),
            (self.rb_all, SCOPE_ALL),
        ):
            rb.setProperty("scope", scope)
            self.scope_buttons.addButton(rb)
            sv.addWidget(rb)
        self.scope_buttons.buttonToggled.connect(self._on_scope_changed)
        v.addWidget(scope_group)

        pick_group = QGroupBox("Selected chats")
        pick_group.setStyleSheet(GROUP_BOX_STYLE)
        pv = QVBoxLayout(pick_group)

        search_row = QHBoxLayout()
        self.chat_search = QLineEdit()
        self.chat_search.setPlaceholderText("Search chats...")
        self.chat_search.textChanged.connect(self._filter_chat_list)
        search_row.addWidget(self.chat_search, 1)
        btn_all = QPushButton("Tick all")
        btn_all.clicked.connect(lambda: self._set_all_checked(True))
        search_row.addWidget(btn_all)
        btn_none = QPushButton("Clear")
        btn_none.clicked.connect(lambda: self._set_all_checked(False))
        search_row.addWidget(btn_none)
        pv.addLayout(search_row)

        self.chat_list = QListWidget()
        pv.addWidget(self.chat_list)

        self.selected_count_lbl = QLabel("")
        self.selected_count_lbl.setStyleSheet(f"color: {current_theme().text_muted}; font-size: 9pt;")
        pv.addWidget(self.selected_count_lbl)

        self.chat_list.itemChanged.connect(self._update_selected_count)
        v.addWidget(pick_group, 1)
        return page

    def _build_style_tab(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(10)

        file_group = QGroupBox("Chat history for style learning (.txt)")
        file_group.setStyleSheet(GROUP_BOX_STYLE)
        fv = QVBoxLayout(file_group)

        hint = QLabel(
            "Point this at a plain-text export of your own WhatsApp chats. "
            "WhatsQT converts it into an agy SKILL so replies sound like you."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {current_theme().text_muted}; font-size: 9pt;")
        fv.addWidget(hint)

        row = QHBoxLayout()
        self.style_input = QLineEdit()
        self.style_input.setPlaceholderText("/path/to/my-whatsapp-history.txt")
        row.addWidget(self.style_input, 1)
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse_style_file)
        row.addWidget(browse)
        fv.addLayout(row)

        btn_row = QHBoxLayout()
        self.learn_btn = QPushButton("Analyse && Learn Style")
        self.learn_btn.setObjectName("primaryButton")
        self.learn_btn.setToolTip(
            "Runs agy once over the history to distil your voice, then writes the SKILL"
        )
        self.learn_btn.clicked.connect(lambda: self._build_skill(learn=True))
        btn_row.addWidget(self.learn_btn)

        self.quick_btn = QPushButton("Rebuild SKILL only")
        self.quick_btn.setToolTip("Regenerates the SKILL from the file without calling agy")
        self.quick_btn.clicked.connect(lambda: self._build_skill(learn=False))
        btn_row.addWidget(self.quick_btn)

        self.open_skill_btn = QPushButton("Open SKILL folder")
        self.open_skill_btn.clicked.connect(self._open_skill_folder)
        btn_row.addWidget(self.open_skill_btn)
        btn_row.addStretch()
        fv.addLayout(btn_row)

        self.skill_status_lbl = QLabel("")
        self.skill_status_lbl.setWordWrap(True)
        self.skill_status_lbl.setStyleSheet("font-size: 9pt;")
        fv.addWidget(self.skill_status_lbl)
        v.addWidget(file_group)

        extra_group = QGroupBox("Extra standing instructions (optional)")
        extra_group.setStyleSheet(GROUP_BOX_STYLE)
        ev = QVBoxLayout(extra_group)
        self.extra_edit = QTextEdit()
        self.extra_edit.setPlaceholderText(
            "e.g. I am travelling until Friday, keep replies short and say I will "
            "call back. Never agree to meetings."
        )
        self.extra_edit.setFixedHeight(80)
        ev.addWidget(self.extra_edit)
        v.addWidget(extra_group)

        test_group = QGroupBox("Dry run (nothing is sent)")
        test_group.setStyleSheet(GROUP_BOX_STYLE)
        tv = QVBoxLayout(test_group)
        trow = QHBoxLayout()
        self.dry_input = QLineEdit()
        self.dry_input.setPlaceholderText("hey, are you free tomorrow evening?")
        trow.addWidget(self.dry_input, 1)
        self.dry_btn = QPushButton("Generate")
        self.dry_btn.clicked.connect(self._dry_run)
        trow.addWidget(self.dry_btn)
        tv.addLayout(trow)
        self.dry_output = QPlainTextEdit()
        self.dry_output.setReadOnly(True)
        self.dry_output.setFixedHeight(70)
        self.dry_output.setPlaceholderText("The generated reply appears here.")
        tv.addWidget(self.dry_output)
        v.addWidget(test_group)
        v.addStretch()
        return page

    def _build_engine_tab(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(10)

        agy_group = QGroupBox("Google Antigravity (agy)")
        agy_group.setStyleSheet(GROUP_BOX_STYLE)
        g = QGridLayout(agy_group)
        g.setVerticalSpacing(8)

        g.addWidget(QLabel("Binary:"), 0, 0)
        self.agy_input = QLineEdit()
        self.agy_input.setPlaceholderText("agy (found on PATH)")
        g.addWidget(self.agy_input, 0, 1)
        agy_browse = QPushButton("Browse...")
        agy_browse.clicked.connect(self._browse_agy)
        g.addWidget(agy_browse, 0, 2)

        g.addWidget(QLabel("Model:"), 1, 0)
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        g.addWidget(self.model_combo, 1, 1, 1, 2)

        g.addWidget(QLabel("Reply timeout:"), 2, 0)
        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(20, 600)
        self.timeout_spin.setSuffix(" s")
        g.addWidget(self.timeout_spin, 2, 1)
        v.addWidget(agy_group)

        beh_group = QGroupBox("Behaviour")
        beh_group.setStyleSheet(GROUP_BOX_STYLE)
        bg = QGridLayout(beh_group)
        bg.setVerticalSpacing(8)

        bg.addWidget(QLabel("Wait for more messages:"), 0, 0)
        self.batch_spin = QSpinBox()
        self.batch_spin.setRange(0, 300)
        self.batch_spin.setSuffix(" s")
        self.batch_spin.setSpecialValueText("reply at once")
        self.batch_spin.setToolTip(
            "Hold a chat this long before replying. Every new message restarts "
            "the wait, so a burst is answered once with all of it in view."
        )
        bg.addWidget(self.batch_spin, 0, 1)

        self.countdown_cb = QCheckBox("Show a countdown while waiting to reply")
        bg.addWidget(self.countdown_cb, 1, 0, 1, 2)

        bg.addWidget(QLabel("Cooldown per chat:"), 2, 0)
        self.cooldown_spin = QSpinBox()
        self.cooldown_spin.setRange(0, 3600)
        self.cooldown_spin.setSuffix(" s")
        self.cooldown_spin.setToolTip("Minimum gap between two automatic replies in the same chat")
        bg.addWidget(self.cooldown_spin, 2, 1)

        bg.addWidget(QLabel("Max replies per chat / hour:"), 3, 0)
        self.cap_spin = QSpinBox()
        self.cap_spin.setRange(0, 200)
        self.cap_spin.setSpecialValueText("unlimited")
        bg.addWidget(self.cap_spin, 3, 1)

        bg.addWidget(QLabel("Messages of context:"), 4, 0)
        self.context_spin = QSpinBox()
        self.context_spin.setRange(2, 200)
        bg.addWidget(self.context_spin, 4, 1)

        bg.addWidget(QLabel("Max reply length:"), 5, 0)
        self.chars_spin = QSpinBox()
        self.chars_spin.setRange(20, 4000)
        self.chars_spin.setSuffix(" chars")
        bg.addWidget(self.chars_spin, 5, 1)

        self.mention_cb = QCheckBox("In groups, only reply when I am mentioned")
        bg.addWidget(self.mention_cb, 6, 0, 1, 2)

        self.skip_media_cb = QCheckBox("Ignore photos, voice notes and other media")
        bg.addWidget(self.skip_media_cb, 7, 0, 1, 2)
        v.addWidget(beh_group)

        warn = QLabel(
            "Automatic replies are sent from your real account. Keep the cooldown "
            "and hourly cap sensible, and review the Activity tab regularly."
        )
        warn.setWordWrap(True)
        warn.setStyleSheet("color: #ff9800; font-size: 9pt;")
        v.addWidget(warn)
        v.addStretch()
        return page

    def _build_activity_tab(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(500)
        self.log_view.setPlaceholderText("Auto reply activity appears here while the dialog is open.")
        from client.theme import current_theme
        theme = current_theme()
        self.log_view.setStyleSheet(
            f"QPlainTextEdit {{ background-color: {theme.bg_input}; border: 1px solid {theme.border}; "
            f"color: {theme.text_primary}; font-family: 'Fira Mono', monospace; font-size: 9pt; }}"
        )
        v.addWidget(self.log_view)
        clear = QPushButton("Clear log")
        clear.clicked.connect(self.log_view.clear)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(clear)
        v.addLayout(row)
        return page

    # -------------------------------------------------------------- loading

    def _load_values(self):
        self.enable_cb.setChecked(config.auto_reply_enabled)

        scope = config.auto_reply_scope
        for rb in self.scope_buttons.buttons():
            if rb.property("scope") == scope:
                rb.setChecked(True)
                break
        else:
            self.rb_selected.setChecked(True)

        self._populate_chat_list()

        self.style_input.setText(config.auto_reply_style_file)
        self.extra_edit.setPlainText(config.auto_reply_extra_instructions)

        configured_agy = str(config.settings.value("auto_reply_agy_path", "") or "")
        self.agy_input.setText(configured_agy)

        self.timeout_spin.setValue(config.auto_reply_timeout)
        self.batch_spin.setValue(config.auto_reply_batch_window)
        self.countdown_cb.setChecked(config.auto_reply_show_countdown)
        self.cooldown_spin.setValue(config.auto_reply_cooldown)
        self.cap_spin.setValue(config.auto_reply_hourly_cap)
        self.context_spin.setValue(config.auto_reply_context_count)
        self.chars_spin.setValue(config.auto_reply_max_chars)
        self.mention_cb.setChecked(config.auto_reply_groups_mention_only)
        self.skip_media_cb.setChecked(config.auto_reply_skip_media)

        self._on_scope_changed()
        self._refresh_skill_status()

    def _populate_chat_list(self):
        selected = set(config.auto_reply_targets)
        bare_selected = {safe_extract_user(s) for s in selected if s}

        self.chat_list.blockSignals(True)
        self.chat_list.clear()
        for chat in self.chats:
            chat_id = chat.get("id")
            if not chat_id:
                continue
            name = display_name(chat)
            label = f"{name}    [group]" if chat.get("isGroup") else name
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, chat_id)
            item.setToolTip(chat_id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            is_on = chat_id in selected or safe_extract_user(chat_id) in bare_selected
            item.setCheckState(Qt.CheckState.Checked if is_on else Qt.CheckState.Unchecked)
            self.chat_list.addItem(item)

        # Keep previously selected chats that are not in the loaded chat list.
        known = {self.chat_list.item(i).data(Qt.ItemDataRole.UserRole)
                 for i in range(self.chat_list.count())}
        for chat_id in sorted(selected - known):
            item = QListWidgetItem(f"{safe_extract_user(chat_id) or chat_id}    [not loaded]")
            item.setData(Qt.ItemDataRole.UserRole, chat_id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.chat_list.addItem(item)

        self.chat_list.blockSignals(False)
        self._update_selected_count()

    def _load_models_async(self):
        current = config.auto_reply_model
        fallback = [
            ("gemini-3.5-flash-medium", "Gemini 3.5 Flash (Medium)"),
            ("gemini-3.5-flash-low", "Gemini 3.5 Flash (Low)"),
            ("gemini-3.5-flash-high", "Gemini 3.5 Flash (High)"),
        ]
        self._set_models(fallback, current)

        # Deliberately unparented: agy takes a few seconds to answer and the
        # thread must not be torn down with the dialog while still running.
        from client.thread_utils import safe_start_thread
        self._models_worker = ModelListWorker()
        self._models_worker.loaded.connect(lambda models: self._set_models(models, current))
        safe_start_thread(self._models_worker)

    def _set_models(self, models: list, current: str):
        if not models:
            return
        # Gemini Flash models first: they are the intended default for replies.
        models = sorted(models, key=lambda m: (0 if "flash" in m[0] else 1, m[0]))
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        for model_id, label in models:
            self.model_combo.addItem(f"{label}  ({model_id})", model_id)
        idx = self.model_combo.findData(current)
        if idx < 0:
            idx = self.model_combo.findData(DEFAULT_AGY_MODEL)
        if idx >= 0:
            self.model_combo.setCurrentIndex(idx)
        else:
            self.model_combo.setEditText(current)
        self.model_combo.blockSignals(False)

    # ------------------------------------------------------------- reactions

    def _on_scope_changed(self, *args):
        selected_mode = self.rb_selected.isChecked()
        self.chat_list.setEnabled(selected_mode)
        self.chat_search.setEnabled(selected_mode)
        self._refresh_status()

    def _filter_chat_list(self, text: str):
        query = (text or "").strip().lower()
        for i in range(self.chat_list.count()):
            item = self.chat_list.item(i)
            item.setHidden(bool(query) and query not in item.text().lower())

    def _set_all_checked(self, checked: bool):
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.chat_list.blockSignals(True)
        for i in range(self.chat_list.count()):
            item = self.chat_list.item(i)
            if not item.isHidden():
                item.setCheckState(state)
        self.chat_list.blockSignals(False)
        self._update_selected_count()

    def _checked_ids(self) -> list:
        ids = []
        for i in range(self.chat_list.count()):
            item = self.chat_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                ids.append(item.data(Qt.ItemDataRole.UserRole))
        return [i for i in ids if i]

    def _update_selected_count(self, *args):
        count = len(self._checked_ids())
        self.selected_count_lbl.setText(f"{count} chat(s) ticked")
        self._refresh_status()

    def _refresh_status(self, *args):
        if not self.enable_cb.isChecked():
            self.status_lbl.setText("Auto Reply Mode is off. Incoming messages are left alone.")
            self.status_lbl.setStyleSheet(f"color: {current_theme().text_muted}; font-size: 9pt;")
            return

        problems = []
        if not ar.agy_available():
            problems.append(f"agy not found at '{config.auto_reply_agy_path}'")
        path = self.style_input.text().strip() if hasattr(self, "style_input") else ""
        if not path:
            problems.append("no chat-history .txt selected")
        elif not os.path.isfile(path):
            problems.append("chat-history .txt does not exist")
        elif not os.path.isfile(ar.skill_path()):
            problems.append("style SKILL not generated yet")
        if self.rb_selected.isChecked() and not self._checked_ids():
            problems.append("no chats ticked")

        if problems:
            self.status_lbl.setText("Not ready: " + "; ".join(problems) + ".")
            self.status_lbl.setStyleSheet("color: #ef5350; font-size: 9pt;")
        else:
            self.status_lbl.setText("Ready. Eligible incoming messages will be answered automatically.")
            self.status_lbl.setStyleSheet("color: #4caf50; font-size: 9pt; font-weight: bold;")

    def _refresh_skill_status(self):
        path = ar.skill_path()
        if not os.path.isfile(path):
            self.skill_status_lbl.setText("No SKILL generated yet.")
            self.skill_status_lbl.setStyleSheet("color: #ff9800; font-size: 9pt;")
            return

        mtime = datetime.fromtimestamp(os.path.getmtime(path)).strftime("%d/%m/%Y %H:%M")
        profile = os.path.join(ar.skill_dir(), "references", "style-profile.md")
        learned = "voice profile learned" if os.path.isfile(profile) else "no learned profile yet"
        if ar.skill_is_current():
            self.skill_status_lbl.setText(f"SKILL up to date ({learned}), built {mtime}.")
            self.skill_status_lbl.setStyleSheet("color: #4caf50; font-size: 9pt;")
        else:
            self.skill_status_lbl.setText(
                f"SKILL built {mtime} from a different file - rebuild recommended ({learned})."
            )
            self.skill_status_lbl.setStyleSheet("color: #ff9800; font-size: 9pt;")

    # ----------------------------------------------------------- file pickers

    def _browse_style_file(self):
        start = os.path.dirname(self.style_input.text().strip()) or os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(
            self, "Select chat history text file", start, "Text files (*.txt);;All files (*)"
        )
        if path:
            self.style_input.setText(path)
            self._refresh_status()

    def _browse_agy(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select agy binary", "/usr/bin", "All files (*)")
        if path:
            self.agy_input.setText(path)
            self._refresh_status()

    def _open_skill_folder(self):
        target = ar.skill_dir()
        os.makedirs(target, exist_ok=True)
        try:
            subprocess.Popen(["xdg-open", target],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            QMessageBox.information(self, "SKILL folder", target)

    # ------------------------------------------------------------ skill build

    def _build_skill(self, learn: bool = True):
        path = self.style_input.text().strip()
        if not path or not os.path.isfile(path):
            QMessageBox.warning(
                self, "Chat history required",
                "Select an existing .txt file containing your chat history first."
            )
            return
        if learn and not ar.agy_available():
            QMessageBox.warning(
                self, "agy not found",
                f"The agy binary was not found at '{config.auto_reply_agy_path}'.\n"
                "Set the correct path in the Engine tab."
            )
            return

        # Persist the settings the build depends on before running it.
        config.auto_reply_style_file = path
        config.auto_reply_agy_path = self.agy_input.text().strip()
        config.auto_reply_model = self._current_model()
        config.auto_reply_timeout = self.timeout_spin.value()

        self.learn_btn.setEnabled(False)
        self.quick_btn.setEnabled(False)
        self.skill_status_lbl.setText("Working...")
        self.skill_status_lbl.setStyleSheet("color: #42a5f5; font-size: 9pt;")
        self._append_log("info", f"Building style SKILL from {os.path.basename(path)}")

        from client.thread_utils import safe_start_thread
        engine = self.engine
        self._build_worker = ar.SkillBuildWorker(path, learn=learn)
        self._build_worker.progress.connect(self._on_build_progress)
        self._build_worker.built.connect(self._on_build_done)
        self._build_worker.failed.connect(self._on_build_failed)
        # Survives the dialog closing mid-build so the engine still picks it up.
        self._build_worker.built.connect(lambda _p: engine.invalidate_skill_cache())
        safe_start_thread(self._build_worker)

    def _on_build_progress(self, text: str):
        self.skill_status_lbl.setText(text)
        self.skill_status_lbl.setStyleSheet("color: #42a5f5; font-size: 9pt;")
        self._append_log("info", text)

    def _on_build_done(self, path: str):
        self.learn_btn.setEnabled(True)
        self.quick_btn.setEnabled(True)
        self.engine.invalidate_skill_cache()
        self._refresh_skill_status()
        self._refresh_status()
        self._append_log("ok", f"Style SKILL written to {path}")

    def _on_build_failed(self, error: str):
        self.learn_btn.setEnabled(True)
        self.quick_btn.setEnabled(True)
        self.skill_status_lbl.setText(f"Failed: {error}")
        self.skill_status_lbl.setStyleSheet("color: #ef5350; font-size: 9pt;")
        self._append_log("error", f"SKILL build failed: {error}")

    # ---------------------------------------------------------------- dry run

    def _dry_run(self):
        incoming = self.dry_input.text().strip() or "hey, are you free tomorrow evening?"
        if not os.path.isfile(ar.skill_path()):
            QMessageBox.warning(
                self, "No style SKILL",
                "Generate the style SKILL first (Style tab)."
            )
            return

        config.auto_reply_agy_path = self.agy_input.text().strip()
        config.auto_reply_model = self._current_model()
        config.auto_reply_timeout = self.timeout_spin.value()
        config.auto_reply_max_chars = self.chars_spin.value()
        config.auto_reply_extra_instructions = self.extra_edit.toPlainText().strip()

        self.dry_btn.setEnabled(False)
        self.dry_output.setPlainText(f"Generating with {config.auto_reply_model}...")

        from client.thread_utils import safe_start_thread
        self._dry_worker = DryRunWorker(incoming)
        self._dry_worker.done.connect(self._on_dry_done)
        self._dry_worker.failed.connect(self._on_dry_failed)
        safe_start_thread(self._dry_worker)

    def _on_dry_done(self, reply: str):
        self.dry_btn.setEnabled(True)
        self.dry_output.setPlainText(reply)
        self._append_log("ok", f"Dry run reply: {reply[:80]}")

    def _on_dry_failed(self, error: str):
        self.dry_btn.setEnabled(True)
        self.dry_output.setPlainText(f"Failed: {error}")
        self._append_log("error", f"Dry run failed: {error}")

    # -------------------------------------------------------------------- log

    def _append_log(self, level: str, text: str):
        stamp = datetime.now().strftime("%H:%M:%S")
        colour = LEVEL_COLOURS.get(level, "#8c929a")
        self.log_view.appendHtml(
            f'<span style="color:#5c6370">{stamp}</span> '
            f'<span style="color:{colour}">{text}</span>'
        )

    # ------------------------------------------------------------------ save

    def _current_model(self) -> str:
        data = self.model_combo.currentData()
        if data:
            return str(data)
        text = self.model_combo.currentText().strip()
        if "(" in text and text.endswith(")"):
            text = text[text.rfind("(") + 1:-1].strip()
        return text or DEFAULT_AGY_MODEL

    def _save(self):
        enabled = self.enable_cb.isChecked()
        scope = SCOPE_SELECTED
        for rb in self.scope_buttons.buttons():
            if rb.isChecked():
                scope = rb.property("scope")
                break

        style_path = self.style_input.text().strip()
        targets = self._checked_ids()

        if enabled:
            if not ar.agy_available():
                QMessageBox.warning(
                    self, "agy not found",
                    f"The agy binary was not found at '{config.auto_reply_agy_path}'.\n"
                    "Fix the path in the Engine tab, or turn Auto Reply Mode off."
                )
                return
            if not style_path or not os.path.isfile(style_path):
                QMessageBox.warning(
                    self, "Chat history required",
                    "Auto Reply Mode needs a .txt file of your chat history to learn your style."
                )
                return
            if not os.path.isfile(ar.skill_path()):
                QMessageBox.warning(
                    self, "Style SKILL missing",
                    "Press \"Analyse & Learn Style\" on the Style tab to build the SKILL first."
                )
                return
            if scope == SCOPE_SELECTED and not targets:
                QMessageBox.warning(
                    self, "No chats selected",
                    "Tick at least one chat, or choose a broader scope."
                )
                return
            if scope == SCOPE_ALL:
                confirm = QMessageBox.question(
                    self, "Reply to everything?",
                    "Every incoming message from every contact and group will be "
                    "answered automatically from your account.\n\nContinue?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if confirm != QMessageBox.StandardButton.Yes:
                    return

        config.auto_reply_scope = scope
        config.auto_reply_targets = targets
        config.auto_reply_style_file = style_path
        config.auto_reply_extra_instructions = self.extra_edit.toPlainText().strip()
        config.auto_reply_agy_path = self.agy_input.text().strip()
        config.auto_reply_model = self._current_model()
        config.auto_reply_timeout = self.timeout_spin.value()
        config.auto_reply_batch_window = self.batch_spin.value()
        config.auto_reply_show_countdown = self.countdown_cb.isChecked()
        config.auto_reply_cooldown = self.cooldown_spin.value()
        config.auto_reply_hourly_cap = self.cap_spin.value()
        config.auto_reply_context_count = self.context_spin.value()
        config.auto_reply_max_chars = self.chars_spin.value()
        config.auto_reply_groups_mention_only = self.mention_cb.isChecked()
        config.auto_reply_skip_media = self.skip_media_cb.isChecked()
        config.auto_reply_enabled = enabled

        self.engine.invalidate_skill_cache()
        self.accept()

    def done(self, r):
        try:
            self.engine.activity.disconnect(self._append_log)
        except TypeError:
            pass

        # Detach any still-running worker from this dialog's own slots so late
        # results cannot touch widgets that are about to be destroyed. Other
        # connections (e.g. the engine's cache invalidation) are left intact.
        pairs = []
        if self._models_worker is not None:
            pairs.append((self._models_worker, "loaded", None))
        if self._build_worker is not None:
            pairs += [
                (self._build_worker, "progress", self._on_build_progress),
                (self._build_worker, "built", self._on_build_done),
                (self._build_worker, "failed", self._on_build_failed),
            ]
        if self._dry_worker is not None:
            pairs += [
                (self._dry_worker, "done", self._on_dry_done),
                (self._dry_worker, "failed", self._on_dry_failed),
            ]
        for worker, name, slot in pairs:
            if not worker.isRunning():
                continue
            try:
                signal = getattr(worker, name)
                signal.disconnect() if slot is None else signal.disconnect(slot)
            except (TypeError, RuntimeError):
                pass

        super().done(r)
        if self.parent():
            top = self.parent().window()
            if top and top.isVisible():
                top.raise_()
                top.activateWindow()
