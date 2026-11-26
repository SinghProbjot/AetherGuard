"""Livello decisionale "System 1" (Laya locale, JEV cloud) sopra il rilevamento.

Quando il rilevatore conferma una presenza ad allarme inserito, descriviamo la
scena in testo e facciamo al modello domande tipizzate:
  cause     choice  intruder | pet | environment | sensor_fault
  threat    score   nessuna .. certa intrusione
  escalate  noul    P(avvisare subito il proprietario)

Modalità:
  annotate  l'etichetta finisce nell'evento e nella notifica, l'allarme segue le regole
  gate      se il modello dice pet/environment/sensor_fault con confidenza >= gate_confidence,
            l'evento viene filtrato (registrato comunque, notifica a bassa priorità)
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import Config
from .models import Decision, Detection, SensingFrame

log = logging.getLogger(__name__)

CAUSES = {
    "intruder": "a human being walking or moving inside the house",
    "pet": "a household animal such as a cat or dog",
    "environment": "fans, curtains, appliances, heating or radio interference, nobody is there",
    "sensor_fault": "malfunctioning, disconnected or noisy sensors",
}
THREAT_LEVELS = ["no threat", "unclear", "likely intrusion", "certain intrusion"]

QUESTIONS = {
    "cause": {
        "type": "choice",
        "instructions": "What most likely caused this detection while the owner is away?",
        "criteria": CAUSES,
    },
    "threat": {
        "type": "score",
        "instructions": "How likely is it that an unauthorized person is inside the house?",
        "criteria": THREAT_LEVELS,
    },
    "escalate": {
        "type": "noul",
        "instructions": "Should the owner be alerted immediately with a high-priority alarm?",
    },
}


def describe(cfg: Config, det: Detection, recent: list[SensingFrame], nodes_expected: int) -> str:
    """Stato in inglese: i checkpoint Laya 'english' sono i più accurati."""
    tz = ZoneInfo(cfg.server.timezone)
    when = datetime.fromtimestamp(det.ts, tz)
    dur = det.ts - det.started_ts
    seen_zones: list[str] = []
    for f in recent:
        for z in f.active_zones():
            if z not in seen_zones:
                seen_zones.append(z)
    online = max((len(f.nodes_online) for f in recent), default=0)
    moving_ratio = sum(1 for f in recent if f.motion_level == "present_moving") / max(len(recent), 1)
    flicker = sum(1 for a, b in zip(recent, recent[1:]) if a.presence != b.presence)
    parts = [
        "Home security system. The alarm is ARMED: the owner left the house and nobody should be inside.",
        f"Local time: {when:%A %H:%M}.",
        f"WiFi motion sensing detected presence for {dur:.0f} seconds"
        f" ({'continuous movement' if det.kind == 'moving' else 'mostly still presence'}).",
        f"Zones with activity, in order: {', '.join(seen_zones) or ', '.join(det.zones) or 'unknown'}.",
        f"Estimated persons: {det.persons}. Peak motion intensity: {det.motion:.2f} on a 0-1 scale.",
        f"Detection confidence: {det.confidence:.2f}. Share of frames with movement: {moving_ratio:.0%}.",
        f"Presence signal toggled on/off {flicker} times in the recent window.",
        f"Sensor nodes online: {online} of {nodes_expected}.",
    ]
    if cfg.decider.context:
        parts.append(f"Household notes: {cfg.decider.context}")
    return " ".join(parts)


class BaseDecider:
    name = "none"

    async def decide(self, state_text: str) -> Decision | None:
        return None


class LayaDecider(BaseDecider):
    """Laya (ConvAI Innovations, Apache 2.0) in locale. pip install laya.
    Primo avvio: scarica ~800 MB da Hugging Face. CPU: ~0.2-0.5 s per richiesta."""

    name = "laya"

    def __init__(self, model: str = "english"):
        self.model = model
        self._agent = None
        self._lock = asyncio.Lock()

    def _load(self):
        import os

        os.environ.setdefault("USE_TF", "0")
        import laya  # type: ignore[import-not-found]

        repo = {
            "english": "convaiinnovations/laya",
            "multilingual": "convaiinnovations/laya-multilingual",
            "typed-decisions": "convaiinnovations/laya-typed-decisions",
        }.get(self.model, self.model)
        log.info("Carico Laya %s ...", repo)
        return laya.load(repo)

    def _predict(self, state_text: str) -> dict:
        if self._agent is None:
            self._agent = self._load()
        return self._agent.predict(state_text, QUESTIONS)

    async def decide(self, state_text: str) -> Decision | None:
        async with self._lock:
            t0 = time.perf_counter()
            res = await asyncio.to_thread(self._predict, state_text)
        return parse_answers(self.name, res, state_text, (time.perf_counter() - t0) * 1000)


class JevDecider(BaseDecider):
    """JEV (TypeSafe AI) è un servizio cloud proprietario in early access: l'API
    pubblica non è documentata. Quando avremo l'accesso, implementare qui la
    chiamata HTTP con le stesse QUESTIONS e mappare la risposta con parse_answers.
    Nota privacy: lo stato testuale (orari, stanze) uscirebbe da casa."""

    name = "jev"

    async def decide(self, state_text: str) -> Decision | None:
        log.warning("Backend JEV non ancora implementato (API non pubblica)")
        return None


def parse_answers(backend: str, res: dict, state_text: str, latency_ms: float) -> Decision:
    a = (res or {}).get("answers", {})
    cause = a.get("cause", {})
    threat = a.get("threat", {})
    esc = a.get("escalate", {})
    score = threat.get("score")
    if isinstance(score, str) and score in THREAT_LEVELS:
        threat_v = THREAT_LEVELS.index(score) / (len(THREAT_LEVELS) - 1)
    else:
        try:
            threat_v = float(score)
            if threat_v > 1:  # indice di classe
                threat_v /= len(THREAT_LEVELS) - 1
        except (TypeError, ValueError):
            threat_v = 0.5
    return Decision(
        backend=backend,
        label=str(cause.get("choice") or "unknown"),
        label_confidence=float(cause.get("confidence") or 0.0),
        threat=round(max(0.0, min(1.0, threat_v)), 3),
        escalate=round(float(esc.get("noul") or 0.0), 3),
        latency_ms=round(latency_ms, 1),
        state_text=state_text,
    )


def should_gate(cfg: Config, d: Decision | None) -> bool:
    if d is None or cfg.decider.mode != "gate":
        return False
    return d.label in ("pet", "environment", "sensor_fault") and d.label_confidence >= cfg.decider.gate_confidence


def make_decider(cfg: Config) -> BaseDecider:
    b = cfg.decider.backend
    if b == "laya":
        return LayaDecider(cfg.decider.laya_model)
    if b == "jev":
        return JevDecider()
    return BaseDecider()
