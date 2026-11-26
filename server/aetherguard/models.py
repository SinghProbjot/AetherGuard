"""Tipi di dominio condivisi."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum


class AlarmState(StrEnum):
    DISARMED = "disarmed"
    ARMING = "arming"        # exit delay: sto uscendo
    ARMED = "armed"          # casa vuota sorvegliata
    PENDING = "pending"      # rilevato qualcuno, entry delay per disinserire
    TRIGGERED = "triggered"  # allarme pieno


@dataclass(slots=True)
class ZoneReading:
    zone: str
    presence: bool
    motion: float           # 0..1
    confidence: float
    node_ids: list[int] = field(default_factory=list)


@dataclass(slots=True)
class SensingFrame:
    ts: float                # epoch seconds
    source: str
    presence: bool
    motion_level: str        # absent | present_still | present_moving
    motion: float            # 0..1
    confidence: float
    persons: int
    zones: list[ZoneReading] = field(default_factory=list)
    nodes_online: list[int] = field(default_factory=list)
    raw: dict | None = None

    def to_dict(self, include_raw: bool = False) -> dict:
        d = asdict(self)
        if not include_raw:
            d.pop("raw", None)
        return d

    def active_zones(self) -> list[str]:
        return [z.zone for z in self.zones if z.presence]


@dataclass(slots=True)
class Detection:
    ts: float
    started_ts: float
    kind: str                # moving | still
    zones: list[str]
    persons: int
    motion: float
    confidence: float


@dataclass(slots=True)
class Decision:
    backend: str
    label: str               # intruder | pet | environment | sensor_fault | unknown
    label_confidence: float
    threat: float            # 0..1
    escalate: float          # P(avvisare subito)
    latency_ms: float
    state_text: str = ""
