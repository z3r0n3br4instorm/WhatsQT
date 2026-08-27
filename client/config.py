"""
Configuration and Persistent Storage for WhatsQT using QSettings.
Persists HostIP/URL, Auth Token, Theme, Auto Reply Mode, and user preferences.
"""

import json
import os
from PyQt6.QtCore import QSettings, QObject, pyqtSignal

# Auto Reply Mode scopes
SCOPE_SELECTED = "selected"   # only the explicitly ticked chats
SCOPE_ALL = "all"             # every chat, contacts and groups
SCOPE_CONTACTS = "contacts"   # every 1:1 contact, no groups
SCOPE_GROUPS = "groups"       # every group, no 1:1 contacts

DEFAULT_AGY_MODEL = "gemini-3.5-flash-medium"

class ConfigManager(QObject):
    config_changed = pyqtSignal(str, object)

    def __init__(self):
        super().__init__()
        # Organization: WhatsQT, App: WhatsQT
        # Persisted in standard user config (e.g. ~/.config/WhatsQT/WhatsQT.conf on Linux)
        self.settings = QSettings("WhatsQT", "WhatsQT")
        self._init_defaults()

    def _init_defaults(self):
        if not self.settings.contains("host_url"):
            self.settings.setValue("host_url", "http://localhost:3000")
        if not self.settings.contains("auth_token"):
            self.settings.setValue("auth_token", "")
        if not self.settings.contains("theme"):
            self.settings.setValue("theme", "qt")
        if not self.settings.contains("auto_connect"):
            self.settings.setValue("auto_connect", True)
        if not self.settings.contains("enable_notifications"):
            self.settings.setValue("enable_notifications", True)
        if not self.settings.contains("poll_interval"):
            self.settings.setValue("poll_interval", 5000)

        # --- Auto Reply Mode defaults ---
        ar_defaults = {
            "auto_reply_enabled": False,
            "auto_reply_scope": SCOPE_SELECTED,
            "auto_reply_targets": "[]",
            "auto_reply_style_file": "",
            "auto_reply_model": DEFAULT_AGY_MODEL,
            "auto_reply_agy_path": "",
            "auto_reply_cooldown": 45,
            "auto_reply_context_count": 24,
            "auto_reply_max_chars": 320,
            "auto_reply_hourly_cap": 12,
            "auto_reply_groups_mention_only": True,
            "auto_reply_skip_media": True,
            "auto_reply_extra_instructions": "",
            "auto_reply_style_signature": "",
            "auto_reply_timeout": 120,
            "auto_reply_batch_window": 30,
            "auto_reply_show_countdown": True,
        }
        for key, val in ar_defaults.items():
            if not self.settings.contains(key):
                self.settings.setValue(key, val)

    @property
    def host_url(self) -> str:
        url = str(self.settings.value("host_url", "http://localhost:3000")).strip()
        # Clean trailing slashes
        if url.endswith("/"):
            url = url[:-1]
        # Auto-prepend http:// if missing scheme
        if not url.startswith("http://") and not url.startswith("https://"):
            url = "http://" + url
        return url

    @host_url.setter
    def host_url(self, value: str):
        val = value.strip()
        if val.endswith("/"):
            val = val[:-1]
        self.settings.setValue("host_url", val)
        self.config_changed.emit("host_url", val)

    @property
    def ws_url(self) -> str:
        http_url = self.host_url
        if http_url.startswith("https://"):
            return "wss://" + http_url[8:]
        elif http_url.startswith("http://"):
            return "ws://" + http_url[7:]
        return "ws://" + http_url

    @property
    def auth_token(self) -> str:
        return str(self.settings.value("auth_token", ""))

    @auth_token.setter
    def auth_token(self, value: str):
        self.settings.setValue("auth_token", value)
        self.config_changed.emit("auth_token", value)

    @property
    def theme(self) -> str:
        val = str(self.settings.value("theme", "qt"))
        if val == "system":
            return "qt"
        return val

    @theme.setter
    def theme(self, value: str):
        self.settings.setValue("theme", value)
        self.config_changed.emit("theme", value)

    @property
    def auto_connect(self) -> bool:
        return bool(self.settings.value("auto_connect", True, type=bool))

    @auto_connect.setter
    def auto_connect(self, value: bool):
        self.settings.setValue("auto_connect", value)
        self.config_changed.emit("auto_connect", value)

    @property
    def enable_notifications(self) -> bool:
        return bool(self.settings.value("enable_notifications", True, type=bool))

    @enable_notifications.setter
    def enable_notifications(self, value: bool):
        self.settings.setValue("enable_notifications", value)
        self.config_changed.emit("enable_notifications", value)

    # ------------------------------------------------------------------
    # Auto Reply Mode
    # ------------------------------------------------------------------

    def _int_setting(self, key: str, default: int) -> int:
        try:
            return int(self.settings.value(key, default))
        except (TypeError, ValueError):
            return default

    def _set(self, key: str, value):
        self.settings.setValue(key, value)
        self.config_changed.emit(key, value)

    @property
    def auto_reply_enabled(self) -> bool:
        return bool(self.settings.value("auto_reply_enabled", False, type=bool))

    @auto_reply_enabled.setter
    def auto_reply_enabled(self, value: bool):
        self._set("auto_reply_enabled", bool(value))

    @property
    def auto_reply_scope(self) -> str:
        val = str(self.settings.value("auto_reply_scope", SCOPE_SELECTED))
        return val if val in (SCOPE_SELECTED, SCOPE_ALL, SCOPE_CONTACTS, SCOPE_GROUPS) else SCOPE_SELECTED

    @auto_reply_scope.setter
    def auto_reply_scope(self, value: str):
        self._set("auto_reply_scope", value)

    @property
    def auto_reply_targets(self) -> list:
        """Explicitly selected chat ids, used when scope is 'selected'."""
        raw = self.settings.value("auto_reply_targets", "[]")
        if isinstance(raw, (list, tuple)):
            return [str(x) for x in raw if x]
        try:
            parsed = json.loads(str(raw) or "[]")
            return [str(x) for x in parsed if x] if isinstance(parsed, list) else []
        except (ValueError, TypeError):
            return []

    @auto_reply_targets.setter
    def auto_reply_targets(self, value):
        ids = sorted({str(x) for x in (value or []) if x})
        self._set("auto_reply_targets", json.dumps(ids))

    @property
    def auto_reply_style_file(self) -> str:
        return str(self.settings.value("auto_reply_style_file", "") or "")

    @auto_reply_style_file.setter
    def auto_reply_style_file(self, value: str):
        self._set("auto_reply_style_file", (value or "").strip())

    @property
    def auto_reply_model(self) -> str:
        return str(self.settings.value("auto_reply_model", DEFAULT_AGY_MODEL) or DEFAULT_AGY_MODEL)

    @auto_reply_model.setter
    def auto_reply_model(self, value: str):
        self._set("auto_reply_model", (value or DEFAULT_AGY_MODEL).strip())

    @property
    def auto_reply_agy_path(self) -> str:
        """Configured agy binary, falling back to whatever is on PATH."""
        configured = str(self.settings.value("auto_reply_agy_path", "") or "").strip()
        if configured:
            return configured
        import shutil
        return shutil.which("agy") or "agy"

    @auto_reply_agy_path.setter
    def auto_reply_agy_path(self, value: str):
        self._set("auto_reply_agy_path", (value or "").strip())

    @property
    def auto_reply_cooldown(self) -> int:
        """Minimum seconds between two auto replies in the same chat."""
        return max(0, self._int_setting("auto_reply_cooldown", 45))

    @auto_reply_cooldown.setter
    def auto_reply_cooldown(self, value: int):
        self._set("auto_reply_cooldown", max(0, int(value)))

    @property
    def auto_reply_context_count(self) -> int:
        return max(2, self._int_setting("auto_reply_context_count", 24))

    @auto_reply_context_count.setter
    def auto_reply_context_count(self, value: int):
        self._set("auto_reply_context_count", max(2, int(value)))

    @property
    def auto_reply_max_chars(self) -> int:
        return max(20, self._int_setting("auto_reply_max_chars", 320))

    @auto_reply_max_chars.setter
    def auto_reply_max_chars(self, value: int):
        self._set("auto_reply_max_chars", max(20, int(value)))

    @property
    def auto_reply_hourly_cap(self) -> int:
        """Runaway guard: max auto replies per chat per rolling hour (0 = unlimited)."""
        return max(0, self._int_setting("auto_reply_hourly_cap", 12))

    @auto_reply_hourly_cap.setter
    def auto_reply_hourly_cap(self, value: int):
        self._set("auto_reply_hourly_cap", max(0, int(value)))

    @property
    def auto_reply_timeout(self) -> int:
        return max(20, self._int_setting("auto_reply_timeout", 120))

    @auto_reply_timeout.setter
    def auto_reply_timeout(self, value: int):
        self._set("auto_reply_timeout", max(20, int(value)))

    @property
    def auto_reply_batch_window(self) -> int:
        """
        Seconds to wait for further messages before answering. The window is
        rolling: every new message in the chat restarts it, so a burst of
        messages is answered once, with all of them in view. 0 replies at once.
        """
        return max(0, self._int_setting("auto_reply_batch_window", 30))

    @auto_reply_batch_window.setter
    def auto_reply_batch_window(self, value: int):
        self._set("auto_reply_batch_window", max(0, int(value)))

    @property
    def auto_reply_show_countdown(self) -> bool:
        return bool(self.settings.value("auto_reply_show_countdown", True, type=bool))

    @auto_reply_show_countdown.setter
    def auto_reply_show_countdown(self, value: bool):
        self._set("auto_reply_show_countdown", bool(value))

    @property
    def auto_reply_groups_mention_only(self) -> bool:
        return bool(self.settings.value("auto_reply_groups_mention_only", True, type=bool))

    @auto_reply_groups_mention_only.setter
    def auto_reply_groups_mention_only(self, value: bool):
        self._set("auto_reply_groups_mention_only", bool(value))

    @property
    def auto_reply_skip_media(self) -> bool:
        return bool(self.settings.value("auto_reply_skip_media", True, type=bool))

    @auto_reply_skip_media.setter
    def auto_reply_skip_media(self, value: bool):
        self._set("auto_reply_skip_media", bool(value))

    @property
    def auto_reply_extra_instructions(self) -> str:
        return str(self.settings.value("auto_reply_extra_instructions", "") or "")

    @auto_reply_extra_instructions.setter
    def auto_reply_extra_instructions(self, value: str):
        self._set("auto_reply_extra_instructions", value or "")

    @property
    def auto_reply_style_signature(self) -> str:
        """Hash of the style .txt the current SKILL was generated from."""
        return str(self.settings.value("auto_reply_style_signature", "") or "")

    @auto_reply_style_signature.setter
    def auto_reply_style_signature(self, value: str):
        self.settings.setValue("auto_reply_style_signature", value or "")

    @property
    def data_dir(self) -> str:
        """Per-user writable directory for generated WhatsQT artefacts."""
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
        path = os.path.join(base, "WhatsQT")
        os.makedirs(path, exist_ok=True)
        return path

    @property
    def agy_workspace(self) -> str:
        """
        Customization root handed to agy. The generated style SKILL lives in
        <agy_workspace>/.agents/skills/whatsqt-chat-style/.
        """
        path = os.path.join(self.data_dir, "agy_workspace")
        os.makedirs(path, exist_ok=True)
        return path

    def save_window_geometry(self, geometry_bytes):
        self.settings.setValue("window_geometry", geometry_bytes)

    def get_window_geometry(self):
        return self.settings.value("window_geometry", None)

    def save_splitter_state(self, splitter_bytes):
        self.settings.setValue("splitter_state", splitter_bytes)

    def get_splitter_state(self):
        return self.settings.value("splitter_state", None)

config = ConfigManager()
