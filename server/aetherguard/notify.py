"""Notifiche: Web Push (PWA) + ntfy opzionale. In futuro: sirena/relè."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
from dataclasses import dataclass
from pathlib import Path

from .config import Config
from .storage import Storage

log = logging.getLogger(__name__)


@dataclass(slots=True)
class Alert:
    title: str
    body: str
    priority: str = "normal"   # low | normal | high
    tag: str = "aetherguard"
    url: str = "/"


class VapidKeys:
    """Chiavi VAPID generate al primo avvio e salvate in data_dir."""

    def __init__(self, data_dir: Path):
        from cryptography.hazmat.primitives import serialization
        from py_vapid import Vapid

        self.pem_path = data_dir / "vapid_private.pem"
        if self.pem_path.exists():
            self.vapid = Vapid.from_file(str(self.pem_path))
        else:
            data_dir.mkdir(parents=True, exist_ok=True)
            self.vapid = Vapid()
            self.vapid.generate_keys()
            self.vapid.save_key(str(self.pem_path))
        raw = self.vapid.public_key.public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        self.public_key_b64 = base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class Notifier:
    def __init__(self, cfg: Config, storage: Storage):
        self.cfg = cfg
        self.storage = storage
        self.vapid: VapidKeys | None = None
        if cfg.notify.webpush:
            try:
                self.vapid = VapidKeys(cfg.data_path)
            except Exception as e:  # noqa: BLE001
                log.error("Web Push disattivato: %s", e)
        self.sent: list[Alert] = []   # utile nei test e per /api/notifications

    async def send(self, alert: Alert) -> None:
        self.sent.append(alert)
        self.sent = self.sent[-50:]
        log.info("NOTIFICA [%s] %s: %s", alert.priority, alert.title, alert.body)
        tasks = []
        if self.vapid:
            tasks.append(asyncio.to_thread(self._webpush_all, alert))
        if self.cfg.notify.ntfy_url and self.cfg.notify.ntfy_topic:
            tasks.append(self._ntfy(alert))
        for r in await asyncio.gather(*tasks, return_exceptions=True):
            if isinstance(r, Exception):
                log.warning("Invio notifica fallito: %s", r)

    def _webpush_all(self, alert: Alert) -> None:
        from pywebpush import WebPushException, webpush

        payload = json.dumps({"title": alert.title, "body": alert.body, "tag": alert.tag,
                              "url": alert.url, "priority": alert.priority})
        urgency = {"low": "low", "normal": "normal", "high": "high"}[alert.priority]
        for sub in self.storage.list_push_subs():
            try:
                webpush(
                    subscription_info=sub,
                    data=payload,
                    vapid_private_key=str(self.vapid.pem_path),
                    vapid_claims={"sub": self.cfg.notify.vapid_subject},
                    ttl=3600,
                    headers={"Urgency": urgency},
                )
            except WebPushException as e:
                status = getattr(e.response, "status_code", None)
                if status in (404, 410):
                    self.storage.remove_push_sub(sub["endpoint"])
                    log.info("Sottoscrizione push scaduta rimossa")
                else:
                    log.warning("Web Push errore %s: %s", status, e)

    async def _ntfy(self, alert: Alert) -> None:
        import httpx

        prio = {"low": 2, "normal": 3, "high": 5}[alert.priority]
        # Pubblicazione JSON: supporta UTF-8 nel titolo (gli header HTTP no).
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.post(self.cfg.notify.ntfy_url.rstrip("/"), json={
                "topic": self.cfg.notify.ntfy_topic,
                "title": alert.title,
                "message": alert.body,
                "priority": prio,
                "tags": ["rotating_light"] if prio == 5 else ["house"],
            })
            r.raise_for_status()
