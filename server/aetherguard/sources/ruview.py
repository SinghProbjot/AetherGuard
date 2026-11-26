"""Adapter RuView: WebSocket /ws/sensing -> SensingFrame.

Schema basato su SensingUpdate di v2/crates/wifi-densepose-sensing-server (main.rs):
  type, timestamp, source, tick, nodes[], features{motion_band_power,...},
  classification{motion_level, presence, confidence}, estimated_persons, persons[] ...
Il parser è tollerante: i campi mancanti hanno default. Le parti per-nodo
(node_inference) vanno verificate con i nodi reali in Fase 3.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator

from ..config import Config
from ..models import SensingFrame, ZoneReading

log = logging.getLogger(__name__)


def _f(v, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _ts(v) -> float:
    t = _f(v, 0.0)
    if t <= 0:
        return time.time()
    if t > 1e12:      # millisecondi
        return t / 1000.0
    return t


def parse_sensing_update(msg: dict, cfg: Config) -> SensingFrame | None:
    if msg.get("type") not in (None, "sensing_update"):
        return None
    cls = msg.get("classification") or {}
    feats = msg.get("features") or {}
    presence = bool(cls.get("presence", False))
    motion_level = str(cls.get("motion_level") or ("present_moving" if presence else "absent"))
    confidence = _f(cls.get("confidence"), 0.0)
    scale = cfg.source.motion_scale or 1.0
    motion = max(0.0, min(1.0, _f(feats.get("motion_band_power")) / scale))

    persons_list = msg.get("persons") or []
    persons = int(_f(msg.get("estimated_persons"), len(persons_list)))
    if presence and persons == 0:
        persons = 1

    nodes = msg.get("nodes") or []
    nodes_online = [int(n["node_id"]) for n in nodes if "node_id" in n]

    # Lettura per zona: se il nodo porta una sua inferenza la usiamo, altrimenti
    # la zona eredita lo stato globale quando ha almeno un nodo attivo.
    zones: list[ZoneReading] = []
    per_node: dict[int, dict] = {}
    for n in nodes:
        inf = n.get("node_inference")
        if isinstance(inf, dict) and "node_id" in n:
            per_node[int(n["node_id"])] = inf
    for z in cfg.zones:
        zn = [nid for nid in z.nodes if nid in nodes_online] if z.nodes else nodes_online
        infs = [per_node[nid] for nid in zn if nid in per_node]
        if infs:
            zp = any(bool(i.get("presence")) for i in infs)
            zm = max(max(0.0, min(1.0, _f(i.get("motion")))) for i in infs)
            zc = max(_f(i.get("confidence")) for i in infs)
        elif zn or not z.nodes:
            zp, zm, zc = presence, motion, confidence
        else:
            zp, zm, zc = False, 0.0, 0.0
        zones.append(ZoneReading(zone=z.name, presence=zp, motion=zm, confidence=zc, node_ids=zn))

    return SensingFrame(
        ts=_ts(msg.get("timestamp")),
        source=str(msg.get("source") or "ruview"),
        presence=presence,
        motion_level=motion_level,
        motion=motion,
        confidence=confidence,
        persons=persons,
        zones=zones,
        nodes_online=nodes_online,
        raw=msg,
    )


class RuViewSource:
    name = "ruview"

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.connected = False

    async def frames(self) -> AsyncIterator[SensingFrame]:
        import websockets

        headers = {}
        if self.cfg.source.ruview_token:
            headers["Authorization"] = f"Bearer {self.cfg.source.ruview_token}"
        backoff = 1.0
        while True:
            try:
                async with websockets.connect(
                    self.cfg.source.ruview_ws_url,
                    additional_headers=headers,
                    max_size=8 * 1024 * 1024,
                    ping_interval=20,
                ) as ws:
                    self.connected = True
                    backoff = 1.0
                    log.info("RuView connesso: %s", self.cfg.source.ruview_ws_url)
                    async for raw in ws:
                        try:
                            msg = json.loads(raw)
                        except (ValueError, TypeError):
                            continue
                        frame = parse_sensing_update(msg, self.cfg)
                        if frame:
                            yield frame
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001 - riconnessione su qualsiasi errore
                log.warning("RuView non raggiungibile (%s), riprovo tra %.0fs", e, backoff)
            self.connected = False
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30.0)
