"""Simulatore: genera messaggi nello stesso formato di RuView (sensing_update)
e li passa per lo stesso parser, così testiamo l'intera catena senza hardware.

Scenari: empty, intruder, pet, noise, owner_return, offline.
"""
from __future__ import annotations

import asyncio
import math
import random
import time
from collections.abc import AsyncIterator

from ..config import Config
from ..models import SensingFrame
from .ruview import parse_sensing_update

SCENARIOS = ("empty", "intruder", "pet", "noise", "owner_return", "offline")


class SimulatorSource:
    name = "simulator"

    def __init__(self, cfg: Config, hz: float = 10.0, seed: int | None = None):
        self.cfg = cfg
        self.hz = hz
        self.rng = random.Random(seed)
        self.scenario = "empty"
        self.scenario_started = time.time()
        self.connected = True
        node_ids = sorted({n for z in cfg.zones for n in z.nodes}) or [1, 2, 3]
        self.node_ids = node_ids

    def set_scenario(self, name: str) -> None:
        if name not in SCENARIOS:
            raise ValueError(f"scenario sconosciuto: {name}")
        self.scenario = name
        self.scenario_started = time.time()

    # ---- generazione -------------------------------------------------
    def _zone_nodes(self, idx: int) -> list[int]:
        zones = [z for z in self.cfg.zones if z.nodes] or None
        if not zones:
            return self.node_ids
        return zones[idx % len(zones)].nodes

    def message(self, now: float) -> dict | None:
        t = now - self.scenario_started
        sc = self.scenario
        presence, level, motion, conf, persons = False, "absent", 0.02, 0.9, 0
        active_nodes: list[int] = []

        if sc == "offline":
            return None
        if sc == "intruder":
            if 3 <= t < 60:
                presence, level, persons = True, "present_moving", 1 if t < 25 else 2
                motion = 0.55 + 0.35 * abs(math.sin(t / 2)) + self.rng.uniform(-0.05, 0.05)
                conf = 0.8 + self.rng.uniform(0, 0.15)
                active_nodes = self._zone_nodes(int(t // 12))
        elif sc == "owner_return":
            if 2 <= t < 40:
                presence, level, persons = True, "present_moving", 1
                motion, conf = 0.5 + self.rng.uniform(-0.1, 0.1), 0.85
                active_nodes = self._zone_nodes(0)
        elif sc == "pet":
            if self.rng.random() < 0.35:
                presence, level, persons = True, "present_moving", 1
                motion, conf = 0.18 + self.rng.uniform(0, 0.12), 0.45 + self.rng.uniform(0, 0.2)
                active_nodes = self._zone_nodes(1)
        elif sc == "noise":
            if self.rng.random() < 0.08:
                presence, level, persons = True, "present_moving", 1
                motion, conf = self.rng.uniform(0.3, 0.9), self.rng.uniform(0.3, 0.7)
                active_nodes = [self.rng.choice(self.node_ids)]

        motion = max(0.0, min(1.0, motion))
        nodes = []
        for nid in self.node_ids:
            here = nid in active_nodes
            nodes.append({
                "node_id": nid,
                "rssi_dbm": -45.0 + self.rng.uniform(-3, 3),
                "subcarrier_count": 64,
                "node_inference": {
                    "presence": presence and here,
                    "motion": motion if here else self.rng.uniform(0, 0.04),
                    "confidence": conf if here else 0.9,
                },
            })
        scale = self.cfg.source.motion_scale or 1.0
        return {
            "type": "sensing_update",
            "timestamp": now,
            "source": "simulator",
            "nodes": nodes,
            "features": {"motion_band_power": motion * scale},
            "classification": {"presence": presence, "motion_level": level, "confidence": conf},
            "estimated_persons": persons,
        }

    async def frames(self) -> AsyncIterator[SensingFrame]:
        period = 1.0 / self.hz
        while True:
            msg = self.message(time.time())
            self.connected = msg is not None
            if msg:
                frame = parse_sensing_update(msg, self.cfg)
                if frame:
                    yield frame
            await asyncio.sleep(period)
