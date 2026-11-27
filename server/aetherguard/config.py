"""Configurazione da TOML + override da variabili d'ambiente."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path

from .i18n import Translator


@dataclass
class ServerCfg:
    host: str = "0.0.0.0"
    port: int = 8700
    token: str = ""
    pin: str = ""
    data_dir: str = "data"
    app_dir: str = "../app/dist"
    timezone: str = "Europe/Rome"
    language: str = "en"                  # lingua delle notifiche: "en" o "it"


@dataclass
class SourceCfg:
    kind: str = "simulator"
    ruview_ws_url: str = "ws://localhost:3000/ws/sensing"
    ruview_token: str = ""
    motion_scale: float = 1.0
    stale_after_s: float = 10.0


@dataclass
class AlarmCfg:
    exit_delay_s: float = 60.0
    entry_delay_s: float = 30.0


@dataclass
class DetectionCfg:
    min_confidence: float = 0.6
    min_motion: float = 0.25
    confirm_s: float = 4.0
    still_confirm_s: float = 20.0
    max_gap_s: float = 1.5
    ignore_zones: list[str] = field(default_factory=list)


@dataclass
class RecordingCfg:
    prebuffer_s: float = 30.0
    frame_hz: float = 5.0
    idle_stop_s: float = 120.0
    max_event_s: float = 1800.0
    quota_gb: float = 20.0
    retention_days: float = 30.0
    record_raw: bool = False


@dataclass
class DeciderCfg:
    backend: str = "none"
    mode: str = "annotate"
    gate_confidence: float = 0.9
    laya_model: str = "english"
    context: str = ""


@dataclass
class NotifyCfg:
    webpush: bool = True
    vapid_subject: str = "mailto:admin@aetherguard.local"
    ntfy_url: str = ""
    ntfy_topic: str = ""


@dataclass
class ZoneCfg:
    name: str
    nodes: list[int] = field(default_factory=list)


@dataclass
class Config:
    server: ServerCfg = field(default_factory=ServerCfg)
    source: SourceCfg = field(default_factory=SourceCfg)
    alarm: AlarmCfg = field(default_factory=AlarmCfg)
    detection: DetectionCfg = field(default_factory=DetectionCfg)
    recording: RecordingCfg = field(default_factory=RecordingCfg)
    decider: DeciderCfg = field(default_factory=DeciderCfg)
    notify: NotifyCfg = field(default_factory=NotifyCfg)
    zones: list[ZoneCfg] = field(default_factory=list)

    @property
    def data_path(self) -> Path:
        return Path(self.server.data_dir)

    def zone_of_node(self, node_id: int) -> str | None:
        for z in self.zones:
            if node_id in z.nodes:
                return z.name
        return None


def _fill(cls, data: dict):
    known = {f.name for f in fields(cls)}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"{cls.__name__}: chiavi sconosciute {sorted(unknown)}")
    return cls(**data)


def load_config(path: str | Path | None) -> Config:
    raw: dict = {}
    if path and Path(path).exists():
        raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    cfg = Config()
    for f in fields(Config):
        if f.name == "zones":
            cfg.zones = [_fill(ZoneCfg, z) for z in raw.get("zones", [])]
        elif f.name in raw:
            setattr(cfg, f.name, _fill(type(getattr(cfg, f.name)), raw[f.name]))
    cfg.server.token = os.environ.get("AG_TOKEN", cfg.server.token)
    cfg.server.pin = os.environ.get("AG_PIN", cfg.server.pin)
    cfg.source.ruview_token = os.environ.get("RUVIEW_API_TOKEN", cfg.source.ruview_token)
    tr = Translator(cfg.server.language)  # valida la lingua all'avvio
    if not cfg.zones:
        cfg.zones = [ZoneCfg(name=tr("default_zone"), nodes=[])]
    return cfg
