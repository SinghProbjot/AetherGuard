"""Rilevamento intrusione con finestra di conferma (anti-falsi allarmi).

Un singolo frame "presenza" non basta: serve continuità per confirm_s secondi
(movimento) o still_confirm_s (presenza ferma), con buchi tollerati max_gap_s.
"""
from __future__ import annotations

from .config import DetectionCfg
from .models import Detection, SensingFrame


class IntrusionDetector:
    def __init__(self, cfg: DetectionCfg):
        self.cfg = cfg
        self.reset()

    def reset(self) -> None:
        self._since: float | None = None
        self._last_active: float | None = None
        self._moving_since: float | None = None
        self._last_moving: float | None = None
        self._fired = False
        self._zones: set[str] = set()
        self._max_persons = 0
        self._max_motion = 0.0
        self._max_conf = 0.0

    def _relevant_zones(self, f: SensingFrame) -> list[str]:
        ign = set(self.cfg.ignore_zones)
        return [z.zone for z in f.zones if z.presence and z.zone not in ign]

    def is_active(self, f: SensingFrame) -> bool:
        return bool(f.presence and f.confidence >= self.cfg.min_confidence and self._relevant_zones(f))

    def is_moving(self, f: SensingFrame) -> bool:
        return f.motion >= self.cfg.min_motion

    def update(self, f: SensingFrame) -> Detection | None:
        now = f.ts
        if self.is_active(f):
            if self._since is None:
                self._since = now
            self._last_active = now
            self._zones.update(self._relevant_zones(f))
            self._max_persons = max(self._max_persons, f.persons)
            self._max_motion = max(self._max_motion, f.motion)
            self._max_conf = max(self._max_conf, f.confidence)
            if self.is_moving(f):
                if self._moving_since is None:
                    self._moving_since = now
                self._last_moving = now
            elif self._last_moving is not None and now - self._last_moving > self.cfg.max_gap_s:
                self._moving_since = self._last_moving = None
        elif self._last_active is not None and now - self._last_active > self.cfg.max_gap_s:
            # Presenza finita: si riparte da zero, un nuovo ingresso può rifare scattare.
            self.reset()
            return None

        if self._fired or self._since is None:
            return None

        kind = None
        if self._moving_since is not None and self._last_moving - self._moving_since >= self.cfg.confirm_s:
            kind = "moving"
        elif self._last_active - self._since >= self.cfg.still_confirm_s:
            kind = "still"
        if kind is None:
            return None
        self._fired = True
        return Detection(
            ts=now,
            started_ts=self._since,
            kind=kind,
            zones=sorted(self._zones),
            persons=self._max_persons,
            motion=round(self._max_motion, 3),
            confidence=round(self._max_conf, 3),
        )
