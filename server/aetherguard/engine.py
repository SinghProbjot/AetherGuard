"""Orchestratore: frame -> rilevatore -> macchina a stati -> registrazione/notifiche/live."""
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from .alarm import AlarmFSM, Transition
from .config import Config
from .decider import BaseDecider, describe, make_decider, should_gate
from .detector import IntrusionDetector
from .models import AlarmState as S
from .models import Decision, Detection, SensingFrame
from .notify import Alert, Notifier
from .recorder import Recorder
from .storage import Storage

log = logging.getLogger(__name__)

GUARDED = (S.ARMED, S.PENDING, S.TRIGGERED)
LIVE_HZ = 2.0
RETENTION_EVERY_S = 3600.0


class LiveHub:
    """Fan-out verso i client WebSocket dell'app."""

    def __init__(self):
        self.queues: set[asyncio.Queue] = set()

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=50)
        self.queues.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.queues.discard(q)

    def publish(self, msg: dict) -> None:
        for q in list(self.queues):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(msg)


class Engine:
    def __init__(self, cfg: Config, storage: Storage, notifier: Notifier, source=None,
                 decider: BaseDecider | None = None, clock: Callable[[], float] = time.time):
        self.cfg = cfg
        self.storage = storage
        self.notifier = notifier
        self.source = source
        self.decider = decider or make_decider(cfg)
        self.clock = clock
        self.hub = LiveHub()
        self.detector = IntrusionDetector(cfg.detection)
        self.recorder = Recorder(cfg.recording, cfg.data_path / "recordings")
        self.recent: deque[SensingFrame] = deque(maxlen=600)
        self.last_frame: SensingFrame | None = None
        self.last_frame_ts: float | None = None
        self.event_id: int | None = None
        self.event_started: float | None = None
        self.last_activity: float | None = None
        self.event_reached_trigger = False
        self.sensors_offline_alerted = False
        self._last_live = 0.0
        self._last_retention = 0.0
        self._tasks: list[asyncio.Task] = []
        self._bg: set[asyncio.Task] = set()
        self.nodes_expected = len({n for z in cfg.zones for n in z.nodes})
        self.fsm = AlarmFSM(cfg.alarm, now=clock())
        self._restore()

    # ---- persistenza stato -------------------------------------------
    def _restore(self) -> None:
        saved = self.storage.kv_get("alarm")
        now = self.clock()
        self.storage.close_open_events(now, "restart")
        if saved and saved.get("state") in (S.ARMING, S.ARMED, S.PENDING, S.TRIGGERED):
            # Riavvio (es. blackout) mentre ero fuori: resto inserito.
            self.fsm.state, self.fsm.since = S.ARMED, now
            self.storage.log("restore", f"riavvio con allarme {saved['state']}: reinserito")
            log.warning("Riavvio con allarme inserito: stato ripristinato ad ARMED")
        self._persist()

    def _persist(self) -> None:
        self.storage.kv_set("alarm", {"state": self.fsm.state, "since": self.fsm.since})

    # ---- comandi -----------------------------------------------------
    async def arm(self, exit_delay_s: float | None = None, by: str = "app") -> bool:
        t = self.fsm.arm(self.clock(), exit_delay_s)
        if not t:
            return False
        self.detector.reset()
        await self._on_transition(t, by)
        return True

    async def disarm(self, by: str = "app") -> bool:
        prev = self.fsm.state
        t = self.fsm.disarm(self.clock())
        if not t:
            return False
        if self.event_id is not None:
            outcome = "disarmed_in_delay" if prev == S.PENDING else "disarmed"
            self._close_event(outcome)
        self.detector.reset()
        self.recorder.clear_prebuffer()   # da disinserito non resta nulla, nemmeno in RAM
        await self._on_transition(t, by)
        return True

    # ---- flusso dati -------------------------------------------------
    async def on_frame(self, f: SensingFrame) -> None:
        self.last_frame = f
        self.last_frame_ts = f.ts
        self.recent.append(f)
        if self.sensors_offline_alerted:
            self.sensors_offline_alerted = False
            self.storage.log("sensors_online", "")
            if self.fsm.state in GUARDED:
                await self.notifier.send(Alert("Sensori di nuovo online", "Il flusso dai sensori è ripreso.",
                                               "normal", "sensors"))
        state = self.fsm.state
        self.recorder.push(f, buffering=state in GUARDED)

        if state in GUARDED:
            det = self.detector.update(f)
            if self.event_id is not None:
                if self.detector.is_active(f):
                    self.last_activity = f.ts
            elif det and state == S.ARMED:
                await self._start_event(det)

        if f.ts - self._last_live >= 1.0 / LIVE_HZ:
            self._last_live = f.ts
            self.hub.publish({"type": "frame", "data": f.to_dict()})

    async def tick(self) -> None:
        now = self.clock()
        t = self.fsm.tick(now)
        if t:
            await self._on_transition(t, "timer")

        if self.event_id is not None:
            idle = now - (self.last_activity or self.event_started or now)
            too_long = now - (self.event_started or now) > self.cfg.recording.max_event_s
            if idle > self.cfg.recording.idle_stop_s or too_long:
                await self._end_event_auto(now)

        stale = self.last_frame_ts is None or now - self.last_frame_ts > self.cfg.source.stale_after_s
        if stale and not self.sensors_offline_alerted and self.last_frame_ts is not None:
            self.sensors_offline_alerted = True
            self.storage.log("sensors_offline", f"nessun dato da {now - self.last_frame_ts:.0f}s")
            if self.fsm.state in GUARDED:
                await self.notifier.send(Alert(
                    "Sensori offline", "Nessun dato dai sensori mentre l'allarme è inserito: "
                    "possibile guasto o manomissione.", "high", "sensors"))

        self.recorder.flush()
        if now - self._last_retention > RETENTION_EVERY_S:
            self._last_retention = now
            self.enforce_retention(now)

    def enforce_retention(self, now: float | None = None) -> list[int]:
        removed = self.recorder.enforce_limits(self.storage.events_with_recordings(), now)
        for eid in removed:
            self.storage.update_event(eid, recording_path=None, recording_bytes=0)
        if removed:
            log.info("Retention: cancellate registrazioni di %d eventi", len(removed))
        return removed

    # ---- eventi ------------------------------------------------------
    async def _start_event(self, det: Detection) -> None:
        eid = self.storage.create_event(det.started_ts, det.ts, det.kind, det.zones,
                                        det.persons, det.motion, det.confidence)
        path = self.recorder.start(eid, det.ts)
        self.storage.update_event(eid, recording_path=str(path))
        self.event_id, self.event_started, self.last_activity = eid, det.started_ts, det.ts
        self.event_reached_trigger = False
        zones = ", ".join(det.zones) or "casa"
        t = self.fsm.detect(self.clock())
        self.hub.publish({"type": "event", "data": {"id": eid, "zones": det.zones, "kind": det.kind}})
        if t and t.new == S.PENDING:
            await self.notifier.send(Alert(
                "Presenza rilevata",
                f"Movimento in {zones}. Allarme tra {self.cfg.alarm.entry_delay_s:.0f}s se non disinserisci.",
                "normal", f"event-{eid}", f"/#/events/{eid}"))
        if t:
            await self._on_transition(t, "detector")
        self._spawn(self._decide(eid, det))

    async def _decide(self, eid: int, det: Detection) -> None:
        if self.decider.name == "none":
            return
        recent = [f for f in self.recent if f.ts >= det.started_ts - 10]
        text = describe(self.cfg, det, recent, self.nodes_expected)
        try:
            d = await self.decider.decide(text)
        except Exception as e:  # noqa: BLE001
            log.exception("Decider fallito: %s", e)
            return
        if d is None:
            return
        self.storage.update_event(eid, decision=asdict(d))
        self.hub.publish({"type": "decision", "data": {"event_id": eid, **asdict(d)}})
        log.info("Decisione %s: %s (%.2f) threat=%.2f", d.backend, d.label, d.label_confidence, d.threat)
        if self.event_id == eid and self.fsm.state == S.PENDING and should_gate(self.cfg, d):
            self._close_event("filtered")
            t = self.fsm.cancel_pending(self.clock(), f"filtered:{d.label}")
            await self.notifier.send(Alert(
                "Evento filtrato", f"Il modello lo classifica come {label_it(d.label)} "
                f"({d.label_confidence:.0%}). Registrazione salvata.", "low", f"event-{eid}", f"/#/events/{eid}"))
            if t:
                await self._on_transition(t, "decider")

    def _close_event(self, outcome: str) -> None:
        if self.event_id is None:
            return
        path, frames, size = self.recorder.stop()
        fields = dict(status="closed", ended_at=self.clock(), outcome=outcome, frames=frames,
                      recording_bytes=size)
        if path:
            fields["recording_path"] = str(path)
        self.storage.update_event(self.event_id, **fields)
        self.hub.publish({"type": "event_closed", "data": {"id": self.event_id, "outcome": outcome}})
        self.event_id = self.event_started = self.last_activity = None

    async def _end_event_auto(self, now: float) -> None:
        eid = self.event_id
        outcome = "triggered" if self.event_reached_trigger else "cleared"
        self._close_event(outcome)
        self.detector.reset()
        t = self.fsm.close_event(now)
        if t:
            await self._on_transition(t, "event_closed")
        await self.notifier.send(Alert(
            "Evento concluso", "Nessun movimento da un po'. Il sistema resta inserito.",
            "normal", f"event-{eid}", f"/#/events/{eid}"))

    # ---- transizioni ---------------------------------------------------
    async def _on_transition(self, t: Transition, by: str) -> None:
        self._persist()
        self.storage.log(t.new.value, f"{t.old.value}->{t.new.value} ({t.reason}, {by})", t.ts)
        self.hub.publish({"type": "state", "data": self.snapshot()})
        log.info("Allarme: %s -> %s (%s)", t.old, t.new, t.reason)
        if t.new == S.TRIGGERED:
            self.event_reached_trigger = True
            ev = self.storage.get_event(self.event_id) if self.event_id else None
            zones = ", ".join(ev["zones"]) if ev and ev.get("zones") else "casa"
            body = f"Presenza in {zones}."
            if ev and ev.get("decision"):
                d = ev["decision"]
                body += f" Modello: {label_it(d['label'])} ({d['label_confidence']:.0%})."
            body += " Registrazione in corso."
            await self.notifier.send(Alert("ALLARME: qualcuno è in casa", body, "high",
                                           f"event-{self.event_id}", f"/#/events/{self.event_id}"))
            # TODO Fase 4: attivare sirena/relè qui.
        elif t.new == S.ARMED and t.reason == "exit_delay_elapsed":
            await self.notifier.send(Alert("Allarme inserito", "La casa è sorvegliata.", "low", "state"))
        elif t.new == S.DISARMED and t.old in (S.PENDING, S.TRIGGERED):
            await self.notifier.send(Alert("Allarme disinserito", f"Disinserito da {by}.", "normal", "state"))

    # ---- stato per API -------------------------------------------------
    def snapshot(self) -> dict:
        now = self.clock()
        f = self.last_frame
        return {
            "state": self.fsm.state.value,
            "since": self.fsm.since,
            "deadline": self.fsm.deadline,
            "now": now,
            "event_id": self.event_id,
            "recording": self.recorder.active,
            "sensors": {
                "source": self.cfg.source.kind,
                "connected": bool(getattr(self.source, "connected", False)),
                "last_frame_age": None if self.last_frame_ts is None else round(now - self.last_frame_ts, 1),
                "offline": self.sensors_offline_alerted,
                "nodes_online": f.nodes_online if f else [],
                "nodes_expected": self.nodes_expected,
            },
            "live": f.to_dict() if f else None,
            "decider": self.decider.name,
            "scenario": getattr(self.source, "scenario", None),
        }

    # ---- runtime -------------------------------------------------------
    def _spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._bg.add(task)
        task.add_done_callback(self._bg.discard)

    async def _consume(self) -> None:
        async for f in self.source.frames():
            try:
                await self.on_frame(f)
            except Exception:  # noqa: BLE001
                log.exception("Errore elaborando un frame")

    async def _ticker(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:  # noqa: BLE001
                log.exception("Errore nel tick")
            await asyncio.sleep(0.5)

    async def start(self) -> None:
        self._tasks = [asyncio.create_task(self._consume()), asyncio.create_task(self._ticker())]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        if self.event_id is not None:
            self._close_event("shutdown")
        self._persist()


def label_it(label: str) -> str:
    return {"intruder": "intruso", "pet": "animale", "environment": "disturbo ambientale",
            "sensor_fault": "guasto sensori"}.get(label, label)


def recordings_root(cfg: Config) -> Path:
    return cfg.data_path / "recordings"
