"""
Configuration and Persistent Storage for WhatsQT using QSettings.
Persists HostIP/URL, Auth Token, Theme, and user preferences.
"""

from PyQt6.QtCore import QSettings, QObject, pyqtSignal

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
            self.settings.setValue("theme", "natura_dark")
        if not self.settings.contains("auto_connect"):
            self.settings.setValue("auto_connect", True)
        if not self.settings.contains("enable_notifications"):
            self.settings.setValue("enable_notifications", True)
        if not self.settings.contains("poll_interval"):
            self.settings.setValue("poll_interval", 5000)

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
        return str(self.settings.value("theme", "natura_dark"))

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

    def save_window_geometry(self, geometry_bytes):
        self.settings.setValue("window_geometry", geometry_bytes)

    def get_window_geometry(self):
        return self.settings.value("window_geometry", None)

    def save_splitter_state(self, splitter_bytes):
        self.settings.setValue("splitter_state", splitter_bytes)

    def get_splitter_state(self):
        return self.settings.value("splitter_state", None)

config = ConfigManager()
