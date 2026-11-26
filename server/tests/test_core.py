from __future__ import annotations

from aetherguard.alarm import AlarmFSM
from aetherguard.config import AlarmCfg, DetectionCfg, RecordingCfg
from aetherguard.decider import QUESTIONS, parse_answers, should_gate
from aetherguard.detector import IntrusionDetector
from aetherguard.models import AlarmState as S
from aetherguard.recorder import Recorder, read_frames
from aetherguard.sources.ruview import parse_sensing_update

from .conftest import frame, sim_frames


# ---- parser RuView --------------------------------------------------------
def test_parse_ruview_message(cfg):
    msg = {
        "type": "sensing_update", "timestamp": 1_800_000_000_000, "source": "esp32", "tick": 5,
        "nodes": [{"node_id": 1, "rssi_dbm": -40}, {"node_id": 3, "rssi_dbm": -50}],
        "features": {"motion_band_power": 0.8},
        "classification": {"motion_level": "present_moving", "presence": True, "confidence": 0.77},
        "estimated_persons": 2,
    }
    f = parse_sensing_update(msg, cfg)
    assert f.ts == 1_800_000_000  # ms -> s
    assert f.presence and f.persons == 2 and f.motion == 0.8
    assert f.nodes_online == [1, 3]
    assert [z.zone for z in f.zones] == ["Soggiorno", "Cucina"]
    assert all(z.presence for z in f.zones)


def test_parse_ignores_other_types_and_bad_values(cfg):
    assert parse_sensing_update({"type": "pose"}, cfg) is None
    f = parse_sensing_update({"type": "sensing_update", "classification": {"confidence": "x"}}, cfg)
    assert f.presence is False and f.confidence == 0.0 and f.persons == 0


# ---- rilevatore -----------------------------------------------------------
def test_detector_needs_continuous_motion():
    d = IntrusionDetector(DetectionCfg(confirm_s=4))
    t0 = 1000.0
    hits = [d.update(frame(t0 + i * 0.1, True)) for i in range(39)]
    assert not any(hits)
    det = d.update(frame(t0 + 4.0, True))
    assert det and det.kind == "moving" and det.zones == ["Soggiorno"]
    assert d.update(frame(t0 + 4.1, True)) is None  # non rifà scattare


def test_detector_flicker_does_not_fire():
    d = IntrusionDetector(DetectionCfg(confirm_s=4, max_gap_s=1.5))
    t = 1000.0
    for _ in range(10):  # 0.5 s presenza, 2 s niente
        for i in range(5):
            assert d.update(frame(t + i * 0.1, True)) is None
        t += 0.5
        for i in range(20):
            assert d.update(frame(t + i * 0.1, False)) is None
        t += 2.0


def test_detector_low_confidence_and_ignored_zone():
    d = IntrusionDetector(DetectionCfg(confirm_s=1, min_confidence=0.6, ignore_zones=["Cucina"]))
    for i in range(30):
        assert d.update(frame(1000 + i * 0.1, True, conf=0.4)) is None
    for i in range(30):
        assert d.update(frame(2000 + i * 0.1, True, zone="Cucina")) is None


def test_detector_still_presence():
    d = IntrusionDetector(DetectionCfg(confirm_s=4, still_confirm_s=10, min_motion=0.3))
    res = [d.update(frame(1000 + i * 0.5, True, motion=0.05)) for i in range(22)]
    fired = [r for r in res if r]
    assert len(fired) == 1 and fired[0].kind == "still"


def test_simulated_scenarios(cfg):
    for scenario, expect in [("intruder", True), ("owner_return", True), ("pet", False),
                             ("noise", False), ("empty", False)]:
        d = IntrusionDetector(cfg.detection)
        hits = [d.update(f) for f in sim_frames(cfg, scenario, 1000.0, 30)]
        assert any(hits) == expect, scenario


# ---- macchina a stati -----------------------------------------------------
def test_fsm_full_cycle():
    m = AlarmFSM(AlarmCfg(exit_delay_s=60, entry_delay_s=30))
    assert m.arm(0).new == S.ARMING
    assert m.tick(59) is None
    assert m.tick(60).new == S.ARMED
    assert m.detect(100).new == S.PENDING
    assert m.tick(129) is None
    assert m.tick(130).new == S.TRIGGERED
    assert m.close_event(200).new == S.ARMED
    assert m.disarm(300).new == S.DISARMED
    assert m.disarm(301) is None
    assert m.detect(302) is None  # da disinserito non succede nulla


# ---- registratore -----------------------------------------------------------
def test_recorder_prebuffer_and_files(tmp_path):
    r = Recorder(RecordingCfg(prebuffer_s=5, frame_hz=5), tmp_path)
    for i in range(100):  # 10 s a 10 Hz
        r.push(frame(1000 + i * 0.1, False), buffering=True)
    assert 20 <= len(r._pre) <= 27  # ~5 s a 5 Hz
    r.push(frame(1011, True), buffering=False)
    assert len(r._pre) == 0  # disinserito: niente in RAM
    for i in range(50):
        r.push(frame(2000 + i * 0.1, False), buffering=True)
    path = r.start(7, 2005)
    for i in range(50):
        r.push(frame(2005 + i * 0.1, True), buffering=True)
    p, frames, size = r.stop()
    assert p == path and p.exists() and size > 0
    rows = read_frames(p)
    assert len(rows) == frames and rows[0]["ts"] < 2005 <= rows[-1]["ts"]
    assert "raw" not in rows[0]


def test_recorder_quota_and_retention(tmp_path):
    r = Recorder(RecordingCfg(quota_gb=300 / 1024**3, retention_days=1), tmp_path)
    recs = []
    for i in range(4):
        p = tmp_path / f"e{i}.jsonl.zst"
        p.write_bytes(b"x" * 100)
        recs.append({"id": i, "started_at": 1000 + i, "recording_path": str(p), "recording_bytes": 100})
    assert r.enforce_limits(recs, now=2000) == [0]  # 400 > 300: via il più vecchio
    recs[1]["started_at"] = 2000 - 2 * 86400
    assert r.enforce_limits(recs[1:], now=2000) == [1]  # troppo vecchio


# ---- decider ----------------------------------------------------------------
def test_parse_laya_answers_and_gate(cfg):
    res = {"answers": {"cause": {"choice": "pet", "confidence": 0.95},
                       "threat": {"score": "no threat"}, "escalate": {"noul": 0.1}}}
    d = parse_answers("laya", res, "txt", 120.0)
    assert d.label == "pet" and d.threat == 0.0 and d.escalate == 0.1
    assert not should_gate(cfg, d)  # default annotate
    cfg.decider.mode = "gate"
    assert should_gate(cfg, d)
    d.label = "intruder"
    assert not should_gate(cfg, d)
    assert set(QUESTIONS) == {"cause", "threat", "escalate"}
