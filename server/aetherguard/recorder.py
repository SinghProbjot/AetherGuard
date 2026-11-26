"""Registrazione eventi: solo ad allarme inserito, con pre-buffer in RAM,
file JSONL compressi (zstd se disponibile, altrimenti gzip), quota e retention.
"""
from __future__ import annotations

import gzip
import json
import logging
import time
from collections import deque
from pathlib import Path

from .config import RecordingCfg
from .models import SensingFrame

log = logging.getLogger(__name__)

try:  # Python 3.14+: zstd nella stdlib
    from compression import zstd as _zstd  # type: ignore[import-not-found]

    EXT = ".jsonl.zst"

    def _open_w(p: Path):
        return _zstd.open(p, "wt", encoding="utf-8")

    def _open_r(p: Path):
        return _zstd.open(p, "rt", encoding="utf-8")
except ImportError:  # pragma: no cover
    EXT = ".jsonl.gz"

    def _open_w(p: Path):
        return gzip.open(p, "wt", encoding="utf-8")

    def _open_r(p: Path):
        return gzip.open(p, "rt", encoding="utf-8")


def open_recording(path: Path):
    if str(path).endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8")
    return _open_r(path)


class Recorder:
    def __init__(self, cfg: RecordingCfg, root: Path):
        self.cfg = cfg
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._pre: deque[dict] = deque()
        self._fh = None
        self.path: Path | None = None
        self.event_id: int | None = None
        self.frames = 0
        self.started: float | None = None
        self._last_written_ts = 0.0

    @property
    def active(self) -> bool:
        return self._fh is not None

    def _row(self, f: SensingFrame) -> dict:
        return f.to_dict(include_raw=self.cfg.record_raw)

    def _due(self, ts: float) -> bool:
        return ts - self._last_written_ts >= (1.0 / self.cfg.frame_hz) * 0.95

    def push(self, f: SensingFrame, buffering: bool) -> None:
        """buffering=True quando l'allarme è inserito: tiene il pre-buffer in RAM."""
        if self.active:
            if self._due(f.ts):
                self._fh.write(json.dumps(self._row(f), separators=(",", ":")) + "\n")
                self._last_written_ts = f.ts
                self.frames += 1
            return
        if not buffering:
            self._pre.clear()
            return
        if not self._pre or self._due_pre(f.ts):
            self._pre.append(self._row(f))
        while self._pre and f.ts - self._pre[0]["ts"] > self.cfg.prebuffer_s:
            self._pre.popleft()

    def clear_prebuffer(self) -> None:
        self._pre.clear()

    def _due_pre(self, ts: float) -> bool:
        return ts - self._pre[-1]["ts"] >= (1.0 / self.cfg.frame_hz) * 0.95

    def start(self, event_id: int, ts: float) -> Path:
        if self.active:
            self.stop()
        day = time.strftime("%Y-%m-%d", time.localtime(ts))
        d = self.root / day
        d.mkdir(parents=True, exist_ok=True)
        self.path = d / f"event-{event_id:06d}{EXT}"
        self._fh = _open_w(self.path)
        self.event_id, self.started, self.frames = event_id, ts, 0
        for row in self._pre:
            self._fh.write(json.dumps(row, separators=(",", ":")) + "\n")
            self.frames += 1
            self._last_written_ts = row["ts"]
        self._pre.clear()
        log.info("Registrazione avviata: %s", self.path)
        return self.path

    def stop(self) -> tuple[Path | None, int, int]:
        if not self.active:
            return None, 0, 0
        self._fh.close()
        self._fh = None
        path, frames = self.path, self.frames
        size = path.stat().st_size if path and path.exists() else 0
        log.info("Registrazione chiusa: %s (%d frame, %d byte)", path, frames, size)
        self.path, self.event_id, self.started = None, None, None
        return path, frames, size

    def flush(self) -> None:
        if self._fh:
            self._fh.flush()

    # ---- pulizia -------------------------------------------------------
    def enforce_limits(self, recordings: list[dict], now: float | None = None) -> list[int]:
        """recordings: [{id, started_at, recording_path, recording_bytes}] dal più vecchio.
        Restituisce gli id degli eventi la cui registrazione è stata cancellata."""
        now = now or time.time()
        quota = int(self.cfg.quota_gb * 1024**3)
        max_age = self.cfg.retention_days * 86400
        total = sum(int(r["recording_bytes"] or 0) for r in recordings)
        removed: list[int] = []
        for r in recordings:
            too_old = now - r["started_at"] > max_age
            over = total > quota
            if not (too_old or over):
                continue
            p = Path(r["recording_path"])
            try:
                p.unlink(missing_ok=True)
                if p.parent != self.root and not any(p.parent.iterdir()):
                    p.parent.rmdir()
            except OSError as e:
                log.warning("Impossibile cancellare %s: %s", p, e)
                continue
            total -= int(r["recording_bytes"] or 0)
            removed.append(r["id"])
        return removed


def read_frames(path: Path, max_points: int = 600) -> list[dict]:
    with open_recording(path) as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    if len(rows) <= max_points:
        return rows
    step = len(rows) / max_points
    return [rows[int(i * step)] for i in range(max_points)]
