"""Notifications Telegram (optionnelles) avec limitation de fréquence."""
import json
import logging
import threading
import time
import urllib.parse
import urllib.request

from . import config

log = logging.getLogger(__name__)


class TelegramNotifier:
    def __init__(self):
        self.enabled = bool(config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT_ID)
        self._last = {}  # (zone, niveau) -> horodatage du dernier message
        if not self.enabled:
            log.info("Telegram désactivé (FIREWATCH_TELEGRAM_TOKEN / _CHAT non définis)")

    def notify(self, key, text: str) -> None:
        """Envoie en arrière-plan, au plus une fois par NOTIFY_COOLDOWN_S pour une même clé."""
        if not self.enabled:
            return
        now = time.monotonic()
        if now - self._last.get(key, -1e9) < config.NOTIFY_COOLDOWN_S:
            return
        self._last[key] = now
        threading.Thread(target=self._send, args=(text,), daemon=True).start()

    def _send(self, text: str) -> None:
        url = f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}/sendMessage"
        data = urllib.parse.urlencode({"chat_id": config.TELEGRAM_CHAT_ID, "text": text}).encode()
        try:
            with urllib.request.urlopen(url, data=data, timeout=10) as resp:
                if not json.load(resp).get("ok"):
                    log.warning("Telegram a refusé le message")
        except Exception as exc:  # réseau absent : on n'interrompt jamais la surveillance
            log.warning("Envoi Telegram échoué : %s", exc)
