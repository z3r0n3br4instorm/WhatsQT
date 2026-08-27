import os
import json
import threading
import time
import requests
import mimetypes
from PyQt6.QtCore import QObject, pyqtSignal, QThread
import websockets
import asyncio

from client.config import config

class WebSocketWorker(QThread):
    raw_message = pyqtSignal(dict)
    ws_connected = pyqtSignal()
    ws_disconnected = pyqtSignal(str)
    ws_error = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self._running = True
        self._loop = None

    def run(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._connect_and_listen())
        except (asyncio.CancelledError, RuntimeError):
            pass
        except Exception as e:
            if self._running:
                self.ws_error.emit(str(e))
        finally:
            try:
                pending = asyncio.all_tasks(self._loop)
                for task in pending:
                    task.cancel()
                if pending:
                    self._loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                self._loop.close()
            except Exception:
                pass

    def stop(self):
        self._running = False
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)
        self.wait(1000)

    async def _connect_and_listen(self):
        while self._running:
            ws_url = config.ws_url
            try:
                if config.auth_token:
                    ws_url += f"?token={config.auth_token}"

                async with websockets.connect(ws_url, ping_interval=20, ping_timeout=20) as ws:
                    self.ws_connected.emit()
                    while self._running:
                        try:
                            msg_str = await asyncio.wait_for(ws.recv(), timeout=25.0)
                            data = json.loads(msg_str)
                            self.raw_message.emit(data)
                        except asyncio.TimeoutError:
                            if not self._running:
                                break
                            await ws.send(json.dumps({"action": "ping"}))
                        except Exception as e:
                            if self._running:
                                self.ws_error.emit(f"WS error: {e}")
                            break
            except Exception as e:
                if self._running:
                    self.ws_disconnected.emit(str(e))
                if not self._running:
                    break
                try:
                    await asyncio.sleep(3)
                except (asyncio.CancelledError, RuntimeError):
                    break


class StatusPollerThread(QThread):
    status_fetched = pyqtSignal(dict)

    def run(self):
        try:
            url = f"{config.host_url}/api/status"
            headers = {}
            if config.auth_token:
                headers["x-auth-token"] = config.auth_token
            res = requests.get(url, headers=headers, timeout=5)
            if res.status_code == 200:
                self.status_fetched.emit(res.json())
        except Exception as e:
            print("Status fetch error:", e)


class WhatsAppAPI(QObject):
    """Primary API Client. Exposes permanent signals for the entire UI."""

    connected = pyqtSignal()
    disconnected = pyqtSignal(str)
    qr_received = pyqtSignal(str, str) # qrRaw, qrDataUrl
    status_changed = pyqtSignal(str, dict) # state, full data
    authenticated = pyqtSignal()
    ready = pyqtSignal(dict) # user info
    message_received = pyqtSignal(dict)
    message_ack = pyqtSignal(dict)
    message_revoked = pyqtSignal(dict)
    message_deleted = pyqtSignal(dict)
    chat_mute_changed = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.ws_worker = None
        self._poller = None

    def start(self):
        self.restart_connection()

    def stop(self):
        if self.ws_worker and self.ws_worker.isRunning():
            self.ws_worker.stop()

    def restart_connection(self):
        self.stop()
        
        from client.thread_utils import safe_start_thread
        # 1. Fetch REST status immediately so UI displays QR or state without waiting for WS handshake
        self._poller = StatusPollerThread()
        self._poller.status_fetched.connect(self._handle_rest_status)
        safe_start_thread(self._poller)

        # 2. Start WebSocket worker
        self.ws_worker = WebSocketWorker()
        self.ws_worker.ws_connected.connect(self.connected.emit)
        self.ws_worker.ws_disconnected.connect(self.disconnected.emit)
        self.ws_worker.ws_error.connect(self.error_occurred.emit)
        self.ws_worker.raw_message.connect(self._handle_ws_event)
        safe_start_thread(self.ws_worker)

    def _handle_rest_status(self, data: dict):
        state = data.get("state", "UNKNOWN")
        qr_raw = data.get("qrRaw") or ""
        qr_data_url = data.get("qrDataUrl") or ""
        user = data.get("user") or {}

        print(f"[API] Initial REST status: {state}, QR present: {bool(qr_raw or qr_data_url)}")
        self.status_changed.emit(state, data)
        if state == "QR_READY" and (qr_raw or qr_data_url):
            self.qr_received.emit(qr_raw, qr_data_url)
        elif state == "READY":
            self.ready.emit(user)

    def _handle_ws_event(self, payload: dict):
        event = payload.get("event")
        data = payload.get("data", {})

        if event == "init":
            state = data.get("state", "UNKNOWN")
            user = data.get("user")
            qr_raw = data.get("qrRaw") or ""
            qr_data_url = data.get("qrDataUrl") or ""
            print(f"[API WS] Init event: {state}")
            self.status_changed.emit(state, data)
            if state == "QR_READY" and (qr_raw or qr_data_url):
                self.qr_received.emit(qr_raw, qr_data_url)
            elif state == "READY":
                self.ready.emit(user or {})

        elif event == "state_change":
            state = data.get("state", "UNKNOWN")
            print(f"[API WS] State changed to: {state}")
            self.status_changed.emit(state, data)

        elif event == "qr":
            qr_raw = data.get("qrRaw", "")
            qr_data_url = data.get("qrDataUrl", "")
            print(f"[API WS] QR received")
            self.qr_received.emit(qr_raw, qr_data_url)

        elif event == "authenticated":
            print(f"[API WS] Authenticated")
            self.authenticated.emit()

        elif event == "ready":
            print(f"[API WS] Ready!")
            self.ready.emit(data.get("user", {}))

        elif event == "disconnected":
            self.disconnected.emit(data.get("reason", "Disconnected"))

        elif event in ("message", "message_create"):
            self.message_received.emit(data)

        elif event == "message_ack":
            self.message_ack.emit(data)

        elif event == "message_revoke":
            self.message_revoked.emit(data)
            self.message_deleted.emit({"messageId": data.get("id"), "chatId": data.get("chatId"), "everyone": True})

        elif event == "message_deleted":
            self.message_deleted.emit(data)

        elif event == "chat_mute_change":
            self.chat_mute_changed.emit(data)

    def _headers(self) -> dict:
        h = {"Content-Type": "application/json"}
        if config.auth_token:
            h["x-auth-token"] = config.auth_token
        return h

    def get_status(self) -> dict:
        url = f"{config.host_url}/api/status"
        res = requests.get(url, headers=self._headers(), timeout=5)
        res.raise_for_status()
        return res.json()

    def get_chats(self) -> list:
        url = f"{config.host_url}/api/chats"
        res = requests.get(url, headers=self._headers(), timeout=15)
        res.raise_for_status()
        return res.json().get("chats", [])

    def get_messages(self, chat_id: str, limit: int = 50) -> list:
        url = f"{config.host_url}/api/chats/{chat_id}/messages?limit={limit}"
        res = requests.get(url, headers=self._headers(), timeout=15)
        res.raise_for_status()
        return res.json().get("messages", [])

    def send_message(self, chat_id: str, body: str, quoted_msg_id: str = None) -> dict:
        url = f"{config.host_url}/api/chats/{chat_id}/messages"
        payload = {"body": body}
        if quoted_msg_id:
            payload["quotedMessageId"] = quoted_msg_id
        res = requests.post(url, headers=self._headers(), json=payload, timeout=15)
        res.raise_for_status()
        return res.json()

    def send_media(self, chat_id: str, file_path: str, caption: str = "", is_audio: bool = False, quoted_msg_id: str = None) -> dict:
        import mimetypes
        url = f"{config.host_url}/api/chats/{chat_id}/media"
        h = {}
        if config.auth_token:
            h["x-auth-token"] = config.auth_token

        filename = os.path.basename(file_path)
        mime_type, _ = mimetypes.guess_type(file_path)
        if not mime_type:
            ext = file_path.lower().split(".")[-1]
            if ext == "png":
                mime_type = "image/png"
            elif ext in ("jpg", "jpeg"):
                mime_type = "image/jpeg"
            elif ext == "webp":
                mime_type = "image/webp"
            elif ext == "gif":
                mime_type = "image/gif"
            elif ext in ("ogg", "opus"):
                mime_type = "audio/ogg"
            elif ext == "mp3":
                mime_type = "audio/mp3"
            elif ext == "wav":
                mime_type = "audio/wav"
            elif ext == "mp4":
                mime_type = "video/mp4"
            elif ext == "pdf":
                mime_type = "application/pdf"
            else:
                mime_type = "application/octet-stream"

        with open(file_path, "rb") as f:
            files = {"file": (filename, f, mime_type)}
            data = {"caption": caption, "filename": filename, "mimetype": mime_type}
            if is_audio:
                data["isAudio"] = "true"
                data["sendAudioAsVoice"] = "true"
            if quoted_msg_id:
                data["quotedMessageId"] = quoted_msg_id
            res = requests.post(url, headers=h, files=files, data=data, timeout=60)
            res.raise_for_status()
            return res.json()

    def send_sticker(self, chat_id: str, base64_data: str, mimetype: str = "image/webp") -> dict:
        url = f"{config.host_url}/api/chats/{chat_id}/stickers"
        res = requests.post(url, headers=self._headers(), json={"base64Data": base64_data, "mimetype": mimetype}, timeout=30)
        res.raise_for_status()
        return res.json()

    def star_sticker(self, message_id: str) -> dict:
        url = f"{config.host_url}/api/messages/{message_id}/star-sticker"
        res = requests.post(url, headers=self._headers(), timeout=10)
        res.raise_for_status()
        return res.json()

    def forward_message(self, message_id: str, target_chat_id: str) -> dict:
        url = f"{config.host_url}/api/messages/{message_id}/forward"
        res = requests.post(url, headers=self._headers(), json={"targetChatId": target_chat_id}, timeout=15)
        res.raise_for_status()
        return res.json()

    def download_media(self, message_id: str) -> bytes:
        url = f"{config.host_url}/api/messages/{message_id}/media"
        h = {}
        if config.auth_token:
            h["x-auth-token"] = config.auth_token
        res = requests.get(url, headers=h, timeout=30)
        res.raise_for_status()
        return res.content

    def mute_chat(self, chat_id: str, duration: int = None, unmute_date: int = None) -> dict:
        url = f"{config.host_url}/api/chats/{chat_id}/mute"
        payload = {}
        if duration is not None:
            payload["duration"] = duration
        if unmute_date is not None:
            payload["unmuteDate"] = unmute_date
        res = requests.post(url, headers=self._headers(), json=payload, timeout=15)
        res.raise_for_status()
        return res.json()

    def unmute_chat(self, chat_id: str) -> dict:
        url = f"{config.host_url}/api/chats/{chat_id}/unmute"
        res = requests.post(url, headers=self._headers(), timeout=15)
        res.raise_for_status()
        return res.json()

    def mark_seen(self, chat_id: str):
        if not chat_id or chat_id == "status@broadcast" or chat_id.endswith("@broadcast"):
            return
        from client.thread_utils import run_in_background
        def _task():
            try:
                url = f"{config.host_url}/api/chats/{chat_id}/seen"
                requests.post(url, headers=self._headers(), timeout=5)
            except Exception:
                pass
        run_in_background(_task)

    def clear_avatar_cache(self):
        try:
            url = f"{config.host_url}/api/chats/clear-avatar-cache"
            requests.post(url, headers=self._headers(), timeout=5)
        except Exception:
            pass

    def delete_message(self, message_id: str, everyone: bool = False) -> dict:
        import urllib.parse
        safe_mid = urllib.parse.quote(str(message_id), safe="")
        url = f"{config.host_url}/api/messages/{safe_mid}/delete"
        res = requests.post(url, headers=self._headers(), json={"everyone": bool(everyone)}, timeout=15)
        res.raise_for_status()
        return res.json()

    def request_restart(self) -> dict:
        url = f"{config.host_url}/api/auth/restart"
        res = requests.post(url, headers=self._headers(), timeout=10)
        res.raise_for_status()
        return res.json()

    def request_logout(self) -> dict:
        url = f"{config.host_url}/api/auth/logout"
        res = requests.post(url, headers=self._headers(), timeout=10)
        res.raise_for_status()
        return res.json()

    def request_pair_code(self, phone_number: str) -> dict:
        url = f"{config.host_url}/api/auth/pair-code"
        # Increase timeout to 60s as WhatsApp Web pairing handshake can take time
        res = requests.post(url, headers=self._headers(), json={"phoneNumber": phone_number}, timeout=60)
        res.raise_for_status()
        return res.json()

api = WhatsAppAPI()
