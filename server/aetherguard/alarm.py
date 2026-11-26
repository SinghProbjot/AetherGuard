"""Macchina a stati dell'allarme. Pura: nessun I/O, il tempo è passato dall'esterno.

DISARMED --arm--> ARMING --(exit delay)--> ARMED --detect--> PENDING
PENDING --(entry delay)--> TRIGGERED --close_event--> ARMED
qualsiasi stato --disarm--> DISARMED
"""
from __future__ import annotations

from dataclasses import dataclass

from .config import AlarmCfg
from .models import AlarmState as S


@dataclass(slots=True)
class Transition:
    old: S
    new: S
    reason: str
    ts: float


class AlarmFSM:
    def __init__(self, cfg: AlarmCfg, state: S = S.DISARMED, now: float = 0.0):
        self.cfg = cfg
        self.state = state
        self.since = now
        self.deadline: float | None = None

    def _go(self, new: S, reason: str, now: float, deadline: float | None = None) -> Transition:
        t = Transition(self.state, new, reason, now)
        self.state, self.since, self.deadline = new, now, deadline
        return t

    def arm(self, now: float, exit_delay_s: float | None = None) -> Transition | None:
        if self.state != S.DISARMED:
            return None
        d = self.cfg.exit_delay_s if exit_delay_s is None else exit_delay_s
        if d <= 0:
            return self._go(S.ARMED, "arm", now)
        return self._go(S.ARMING, "arm", now, now + d)

    def disarm(self, now: float) -> Transition | None:
        if self.state == S.DISARMED:
            return None
        return self._go(S.DISARMED, "disarm", now)

    def detect(self, now: float) -> Transition | None:
        if self.state != S.ARMED:
            return None
        if self.cfg.entry_delay_s <= 0:
            return self._go(S.TRIGGERED, "detect", now)
        return self._go(S.PENDING, "detect", now, now + self.cfg.entry_delay_s)

    def cancel_pending(self, now: float, reason: str) -> Transition | None:
        """Evento filtrato (es. decider in modalità gate): si torna ad ARMED."""
        if self.state != S.PENDING:
            return None
        return self._go(S.ARMED, reason, now)

    def close_event(self, now: float) -> Transition | None:
        """Evento concluso (nessuna presenza da un po'): ripristino in ARMED."""
        if self.state not in (S.PENDING, S.TRIGGERED):
            return None
        return self._go(S.ARMED, "event_closed", now)

    def tick(self, now: float) -> Transition | None:
        if self.deadline is None or now < self.deadline:
            return None
        if self.state == S.ARMING:
            return self._go(S.ARMED, "exit_delay_elapsed", now)
        if self.state == S.PENDING:
            return self._go(S.TRIGGERED, "entry_delay_elapsed", now)
        return None
