"""API REST + WebSocket per l'app, e hosting della PWA buildata."""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__
from .config import Config
from .engine import Engine
from .notify import Alert, Notifier
from .recorder import read_frames
from .sources import SCENARIOS, make_source
from .storage import Storage

log = logging.getLogger(__name__)

PIN_MAX_FAILS = 5
PIN_LOCK_S = 300


class ArmBody(BaseModel):
    exit_delay_s: float | None = None


class DisarmBody(BaseModel):
    pin: str


class PushSubBody(BaseModel):
    endpoint: str
    keys: dict
    expirationTime: float | None = None


class ScenarioBody(BaseModel):
    scenario: str


def create_app(cfg: Config, engine: Engine | None = None, start_engine: bool = True) -> FastAPI:
    if not cfg.server.token:
        raise SystemExit("Configura server.token (o env AG_TOKEN): senza token l'API sarebbe aperta.")

    storage = engine.storage if engine else Storage(cfg.data_path / "aetherguard.sqlite")
    if engine is None:
        notifier = Notifier(cfg, storage)
        engine = Engine(cfg, storage, notifier, source=make_source(cfg))
    pin_state = {"fails": 0, "locked_until": 0.0}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if start_engine and engine.source is not None:
            await engine.start()
        yield
        if start_engine:
            await engine.stop()

    app = FastAPI(title="AetherGuard Core", version=__version__, lifespan=lifespan)
    app.state.engine = engine

    def check_token(token: str | None) -> bool:
        return bool(token) and hmac.compare_digest(token.encode(), cfg.server.token.encode())

    def auth(authorization: str | None = Header(default=None)) -> None:
        tok = authorization.removeprefix("Bearer ").strip() if authorization else None
        if not check_token(tok):
            raise HTTPException(401, "token non valido")

    # ---- pubblico ---------------------------------------------------------
    @app.get("/api/health")
    def health():
        return {"ok": True, "version": __version__}

    # ---- stato e comandi -------------------------------------------------
    @app.get("/api/state", dependencies=[Depends(auth)])
    def state():
        return engine.snapshot()

    @app.get("/api/config", dependencies=[Depends(auth)])
    def config():
        return {
            "zones": [{"name": z.name, "nodes": z.nodes} for z in cfg.zones],
            "alarm": vars(cfg.alarm),
            "recording": {k: getattr(cfg.recording, k) for k in ("quota_gb", "retention_days", "prebuffer_s")},
            "decider": {"backend": cfg.decider.backend, "mode": cfg.decider.mode},
            "source": cfg.source.kind,
            "scenarios": list(SCENARIOS) if cfg.source.kind == "simulator" else [],
            "pin_required": bool(cfg.server.pin),
        }

    @app.post("/api/arm", dependencies=[Depends(auth)])
    async def arm(body: ArmBody | None = None):
        ok = await engine.arm(body.exit_delay_s if body else None)
        if not ok:
            raise HTTPException(409, f"impossibile inserire dallo stato {engine.fsm.state}")
        return engine.snapshot()

    @app.post("/api/disarm", dependencies=[Depends(auth)])
    async def disarm(body: DisarmBody):
        now = time.time()
        if now < pin_state["locked_until"]:
            raise HTTPException(429, f"troppi tentativi, riprova tra {pin_state['locked_until'] - now:.0f}s")
        if cfg.server.pin and not hmac.compare_digest(body.pin.encode(), cfg.server.pin.encode()):
            pin_state["fails"] += 1
            storage.log("pin_fail", f"tentativo {pin_state['fails']}")
            if pin_state["fails"] >= PIN_MAX_FAILS:
                pin_state["fails"], pin_state["locked_until"] = 0, now + PIN_LOCK_S
                await engine.notifier.send(Alert("PIN errato ripetuto",
                                                 "Disinserimento bloccato per 5 minuti.", "high", "pin"))
            raise HTTPException(403, "PIN errato")
        pin_state["fails"] = 0
        await engine.disarm()
        return engine.snapshot()

    # ---- eventi ---------------------------------------------------------
    @app.get("/api/events", dependencies=[Depends(auth)])
    def events(limit: int = Query(50, le=500), offset: int = 0):
        return storage.list_events(limit, offset)

    @app.get("/api/events/{event_id}", dependencies=[Depends(auth)])
    def event(event_id: int):
        ev = storage.get_event(event_id)
        if not ev:
            raise HTTPException(404)
        return ev

    @app.get("/api/events/{event_id}/frames", dependencies=[Depends(auth)])
    async def event_frames(event_id: int, max_points: int = Query(600, le=5000)):
        ev = storage.get_event(event_id)
        if not ev:
            raise HTTPException(404)
        p = ev.get("recording_path")
        if not p or not Path(p).exists():
            return []
        if engine.recorder.active and engine.recorder.event_id == event_id:
            engine.recorder.flush()
            return []  # registrazione ancora aperta: il file zstd non è completo
        return await asyncio.to_thread(read_frames, Path(p), max_points)

    @app.delete("/api/events/{event_id}", dependencies=[Depends(auth)])
    def delete_event(event_id: int):
        ev = storage.get_event(event_id)
        if not ev:
            raise HTTPException(404)
        if ev["status"] == "open":
            raise HTTPException(409, "evento ancora in corso")
        if ev.get("recording_path"):
            Path(ev["recording_path"]).unlink(missing_ok=True)
        storage.delete_event(event_id)
        return {"ok": True}

    @app.get("/api/log", dependencies=[Depends(auth)])
    def arm_log(limit: int = Query(100, le=1000)):
        return storage.list_log(limit)

    # ---- push -----------------------------------------------------------
    @app.get("/api/push/vapid", dependencies=[Depends(auth)])
    def vapid():
        if not engine.notifier.vapid:
            raise HTTPException(503, "Web Push non configurato")
        return {"public_key": engine.notifier.vapid.public_key_b64}

    @app.post("/api/push/subscribe", dependencies=[Depends(auth)])
    def subscribe(body: PushSubBody):
        storage.add_push_sub(body.model_dump())
        return {"ok": True}

    @app.post("/api/push/test", dependencies=[Depends(auth)])
    async def push_test():
        await engine.notifier.send(Alert("AetherGuard", "Notifica di prova: funziona.", "normal", "test"))
        return {"ok": True}

    # ---- simulatore -----------------------------------------------------
    @app.post("/api/dev/scenario", dependencies=[Depends(auth)])
    def scenario(body: ScenarioBody):
        if cfg.source.kind != "simulator":
            raise HTTPException(400, "disponibile solo con source.kind = simulator")
        try:
            engine.source.set_scenario(body.scenario)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        return {"scenario": body.scenario}

    # ---- live -----------------------------------------------------------
    @app.websocket("/ws/live")
    async def live(ws: WebSocket):
        await ws.accept()
        try:
            first = json.loads(await asyncio.wait_for(ws.receive_text(), timeout=5))
        except (asyncio.TimeoutError, ValueError, WebSocketDisconnect):
            await ws.close(code=4401)
            return
        if not check_token(first.get("token")):
            await ws.close(code=4401)
            return
        q = engine.hub.subscribe()
        try:
            await ws.send_json({"type": "state", "data": engine.snapshot()})
            while True:
                msg = await q.get()
                await ws.send_json(msg)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            engine.hub.unsubscribe(q)

    # ---- PWA ------------------------------------------------------------
    app_dir = Path(cfg.server.app_dir)
    if app_dir.is_dir() and (app_dir / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=app_dir / "assets", check_dir=False), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            f = (app_dir / path).resolve()
            if path and f.is_file() and app_dir.resolve() in f.parents:
                return FileResponse(f)
            return FileResponse(app_dir / "index.html")
    else:
        @app.get("/", include_in_schema=False)
        def root():
            return JSONResponse({"aetherguard": __version__, "app": "non buildata (cd app && npm run build)"})

    return app
