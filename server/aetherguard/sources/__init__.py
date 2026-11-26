from ..config import Config
from .ruview import RuViewSource, parse_sensing_update
from .simulator import SCENARIOS, SimulatorSource


def make_source(cfg: Config):
    if cfg.source.kind == "ruview":
        return RuViewSource(cfg)
    if cfg.source.kind == "simulator":
        return SimulatorSource(cfg)
    raise ValueError(f"source.kind sconosciuto: {cfg.source.kind}")


__all__ = ["make_source", "RuViewSource", "SimulatorSource", "SCENARIOS", "parse_sensing_update"]
