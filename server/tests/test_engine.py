from __future__ import annotations

from fastapi.testclient import TestClient

from aetherguard.api import create_app
from aetherguard.decider import BaseDecider
from aetherguard.engine import Engine
from aetherguard.models import AlarmState as S
from aetherguard.models import Decision
from aetherguard.notify import Notifier
from aetherguard.recorder import read_frames
from aetherguard.storage import Storage

from .conftest import frame


def make_engine(cfg, clock, decider=None) -> Engine:
    st = Storage(cfg.data_path / "t.sqlite")
    return Engine(cfg, st, Notifier(cfg, st), source=None, decider=decider, clock=clock)


async def feed(eng, clock, seconds, presence, hz=10, **kw):
    for _ in range(int(seconds * hz)):
        clock.t += 1 / hz
        await eng.on_frame(frame(clock.t, presence, **kw))
        await eng.tick()


async def test_intrusion_flow(cfg, clock):
    eng = make_engine(cfg, clock)
    await feed(eng, clock, 5, False)                 # disinserito: niente buffer
    assert eng.recorder._pre == type(eng.recorder._pre)()
    assert await eng.arm()
    assert eng.fsm.state == S.ARMED
    await feed(eng, clock, 10, False)                # casa vuota
    await feed(eng, clock, 5, True)                  # entra qualcuno
    assert eng.fsm.state == S.PENDING and eng.event_id
    eid = eng.event_id
    assert eng.notifier.sent[-1].title == "Presenza rilevata"
    await feed(eng, clock, 30, True)                 # nessuno disinserisce
    assert eng.fsm.state == S.TRIGGERED
    assert any(a.priority == "high" for a in eng.notifier.sent)
    await feed(eng, clock, cfg.recording.idle_stop_s + 2, False)
    assert eng.fsm.state == S.ARMED and eng.event_id is None
    ev = eng.storage.get_event(eid)
    assert ev["outcome"] == "triggered" and ev["status"] == "closed" and ev["frames"] > 0
    rows = read_frames(__import__("pathlib").Path(ev["recording_path"]), 10_000)
    assert rows[0]["presence"] is False             # il pre-buffer c'è
    assert any(r["presence"] for r in rows)


async def test_owner_returns_and_disarms(cfg, clock):
    eng = make_engine(cfg, clock)
    await eng.arm()
    await feed(eng, clock, 6, True)
    assert eng.fsm.state == S.PENDING
    eid = eng.event_id
    assert await eng.disarm()
    assert eng.fsm.state == S.DISARMED
    assert eng.storage.get_event(eid)["outcome"] == "disarmed_in_delay"
    await feed(eng, clock, 10, True)                 # disinserito: nessun nuovo evento
    assert len(eng.storage.list_events()) == 1


async def test_sensors_offline_alert(cfg, clock):
    eng = make_engine(cfg, clock)
    await eng.arm()
    await feed(eng, clock, 2, False)
    clock.t += cfg.source.stale_after_s + 1
    await eng.tick()
    assert eng.notifier.sent[-1].title == "Sensori offline"


async def test_restart_keeps_armed(cfg, clock):
    eng = make_engine(cfg, clock)
    await eng.arm()
    await feed(eng, clock, 6, True)
    eng.storage.close()
    eng2 = make_engine(cfg, clock)
    assert eng2.fsm.state == S.ARMED
    assert eng2.storage.list_events()[0]["outcome"] == "restart"


class PetDecider(BaseDecider):
    name = "fake"

    async def decide(self, state_text):
        assert "ARMED" in state_text
        return Decision("fake", "pet", 0.97, 0.0, 0.05, 1.0, state_text)


async def test_decider_gate_filters_event(cfg, clock):
    import asyncio

    cfg.decider.mode = "gate"
    eng = make_engine(cfg, clock, decider=PetDecider())
    await eng.arm()
    await feed(eng, clock, 6, True)
    await asyncio.sleep(0)                            # lascia girare il task del decider
    await asyncio.sleep(0)
    ev = eng.storage.list_events()[0]
    assert ev["outcome"] == "filtered" and ev["decision"]["label"] == "pet"
    assert eng.fsm.state == S.ARMED
    assert eng.notifier.sent[-1].title == "Evento filtrato"


def test_api_auth_and_pin(cfg, clock):
    eng = make_engine(cfg, clock)
    app = create_app(cfg, engine=eng, start_engine=False)
    c = TestClient(app)
    assert c.get("/api/health").json()["ok"]
    assert c.get("/api/state").status_code == 401
    h = {"Authorization": "Bearer test-token"}
    assert c.post("/api/arm", headers=h, json={}).json()["state"] == "armed"
    assert c.post("/api/arm", headers=h, json={}).status_code == 409
    assert c.post("/api/disarm", headers=h, json={"pin": "0000"}).status_code == 403
    assert c.post("/api/disarm", headers=h, json={"pin": "1234"}).json()["state"] == "disarmed"
    log = c.get("/api/log", headers=h).json()
    assert {r["action"] for r in log} >= {"armed", "disarmed", "pin_fail"}
    with c.websocket_connect("/ws/live") as ws:
        ws.send_json({"token": "test-token"})
        assert ws.receive_json()["type"] == "state"
