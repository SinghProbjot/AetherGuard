"""Testi rivolti all'utente (notifiche push/ntfy) nelle lingue supportate.

La lingua si sceglie con server.language. L'app ha le sue traduzioni (app/src/i18n.ts):
qui ci sono solo i messaggi che partono dal server senza passare dall'app.
"""
from __future__ import annotations

LANGUAGES = ("en", "it")
DEFAULT_LANGUAGE = "en"

_TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "home": "home",
        "default_zone": "Home",
        "label.intruder": "intruder",
        "label.pet": "pet",
        "label.environment": "environmental disturbance",
        "label.sensor_fault": "sensor fault",
        "by.app": "the app",
        "by.timer": "timer",
        "by.detector": "detector",
        "by.decider": "decision model",
        "by.event_closed": "end of event",
        "push.test.body": "Test notification: it works.",
        "pin.locked.title": "Repeated wrong PIN",
        "pin.locked.body": "Disarming is blocked for 5 minutes.",
        "sensors.online.title": "Sensors back online",
        "sensors.online.body": "The sensor data stream has resumed.",
        "sensors.offline.title": "Sensors offline",
        "sensors.offline.body": "No data from the sensors while the alarm is armed: possible fault or tampering.",
        "presence.title": "Presence detected",
        "presence.body": "Movement in {zones}. Alarm in {delay}s unless you disarm.",
        "filtered.title": "Event filtered",
        "filtered.body": "The model classifies it as {label} ({conf}). Recording saved.",
        "event_closed.title": "Event ended",
        "event_closed.body": "No movement for a while. The system stays armed.",
        "triggered.title": "ALARM: someone is in the house",
        "triggered.body": "Presence in {zones}.",
        "triggered.model": " Model: {label} ({conf}).",
        "triggered.rec": " Recording in progress.",
        "armed.title": "Alarm armed",
        "armed.body": "The house is protected.",
        "disarmed.title": "Alarm disarmed",
        "disarmed.body": "Disarmed by {by}.",
    },
    "it": {
        "home": "casa",
        "default_zone": "Casa",
        "label.intruder": "intruso",
        "label.pet": "animale",
        "label.environment": "disturbo ambientale",
        "label.sensor_fault": "guasto sensori",
        "by.app": "l'app",
        "by.timer": "timer",
        "by.detector": "rilevatore",
        "by.decider": "modello decisionale",
        "by.event_closed": "fine evento",
        "push.test.body": "Notifica di prova: funziona.",
        "pin.locked.title": "PIN errato ripetuto",
        "pin.locked.body": "Disinserimento bloccato per 5 minuti.",
        "sensors.online.title": "Sensori di nuovo online",
        "sensors.online.body": "Il flusso dai sensori è ripreso.",
        "sensors.offline.title": "Sensori offline",
        "sensors.offline.body": "Nessun dato dai sensori mentre l'allarme è inserito: possibile guasto o manomissione.",
        "presence.title": "Presenza rilevata",
        "presence.body": "Movimento in {zones}. Allarme tra {delay}s se non disinserisci.",
        "filtered.title": "Evento filtrato",
        "filtered.body": "Il modello lo classifica come {label} ({conf}). Registrazione salvata.",
        "event_closed.title": "Evento concluso",
        "event_closed.body": "Nessun movimento da un po'. Il sistema resta inserito.",
        "triggered.title": "ALLARME: qualcuno è in casa",
        "triggered.body": "Presenza in {zones}.",
        "triggered.model": " Modello: {label} ({conf}).",
        "triggered.rec": " Registrazione in corso.",
        "armed.title": "Allarme inserito",
        "armed.body": "La casa è sorvegliata.",
        "disarmed.title": "Allarme disinserito",
        "disarmed.body": "Disinserito da {by}.",
    },
}


class Translator:
    def __init__(self, language: str = DEFAULT_LANGUAGE):
        if language not in LANGUAGES:
            raise ValueError(f"server.language: '{language}' non supportata, usa una di {list(LANGUAGES)}")
        self.language = language
        self._t = _TEXTS[language]

    def __call__(self, key: str, **params) -> str:
        text = self._t.get(key) or _TEXTS[DEFAULT_LANGUAGE].get(key, key)
        return text.format(**params) if params else text

    def label(self, label: str) -> str:
        return self(f"label.{label}") if f"label.{label}" in self._t else label

    def by(self, who: str) -> str:
        return self(f"by.{who}") if f"by.{who}" in self._t else who
