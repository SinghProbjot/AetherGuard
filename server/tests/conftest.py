from __future__ import annotations

import pytest

from aetherguard.config import Config, ZoneCfg
from aetherguard.models import SensingFrame, ZoneReading
from aetherguard.sources.ruview import parse_sensing_update
from aetherguard.sources.simulator import SimulatorSource


class FakeClock:
    def __init__(self, t: float = 1_800_000_000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def cfg(tmp_path) -> Config:
    c = Config()
    c.server.token = "test-token"
    c.server.pin = "1234"
    c.server.data_dir = str(tmp_path / "data")
    c.server.app_dir = str(tmp_path / "noapp")
    c.notify.webpush = False
    c.alarm.exit_delay_s = 0
    c.alarm.entry_delay_s = 30
    c.zones = [ZoneCfg("Soggiorno", [1, 2]), ZoneCfg("Cucina", [3])]
    return c


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def frame(ts: float, presence: bool, motion: float = 0.7, conf: float = 0.9, zone: str = "Soggiorno",
          persons: int = 1) -> SensingFrame:
    zones = [ZoneReading("Soggiorno", presence and zone == "Soggiorno", motion, conf, [1, 2]),
             ZoneReading("Cucina", presence and zone == "Cucina", motion, conf, [3])]
    return SensingFrame(ts=ts, source="test", presence=presence,
                        motion_level="present_moving" if presence else "absent",
                        motion=motion if presence else 0.0, confidence=conf,
                        persons=persons if presence else 0, zones=zones, nodes_online=[1, 2, 3])


def sim_frames(cfg: Config, scenario: str, start: float, seconds: float, hz: float = 10.0, seed: int = 1):
    sim = SimulatorSource(cfg, hz=hz, seed=seed)
    sim.set_scenario(scenario)
    sim.scenario_started = start
    out = []
    for i in range(int(seconds * hz)):
        msg = sim.message(start + i / hz)
        if msg:
            out.append(parse_sensing_update(msg, cfg))
    return out
