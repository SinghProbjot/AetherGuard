import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AgEvent,
  AlarmState,
  ApiError,
  AppConfig,
  Frame,
  LogRow,
  Snapshot,
  api,
  connectLive,
  enablePush,
  getToken,
  setToken,
} from "./api";
import { LanguagePicker, MsgKey, T, useI18n } from "./i18n";

// ---- utilità ----------------------------------------------------------------
const STATE_CLS: Record<AlarmState, string> = {
  disarmed: "s-off",
  arming: "s-arming",
  armed: "s-on",
  pending: "s-pending",
  triggered: "s-alarm",
};

const fmtBytes = (b: number) =>
  b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : b > 1e3 ? `${(b / 1e3).toFixed(0)} kB` : `${b} B`;
const fmtDur = (s: number) => (s >= 60 ? `${Math.floor(s / 60)}m ${Math.round(s % 60)}s` : `${Math.round(s)}s`);

function useFormat() {
  const { locale } = useI18n();
  return useMemo(
    () => ({
      time: (ts: number) =>
        new Date(ts * 1000).toLocaleString(locale, { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }),
      clock: (ts: number) =>
        new Date(ts * 1000).toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
    }),
    [locale]
  );
}

/** Messaggio d'errore localizzato: i codici HTTP noti diventano testi tradotti. */
function errText(e: unknown, t: T, overrides: Partial<Record<number, MsgKey>> = {}): string {
  if (e instanceof ApiError) {
    if (e.status === 429) return t("err.locked", { s: e.retryAfter ?? "…" });
    const key = overrides[e.status] ?? ({ 401: "err.invalidToken", 503: "err.pushNotConfigured" } as Record<number, MsgKey>)[e.status];
    if (key) return t(key);
    return e.message;
  }
  if (e instanceof TypeError) return t("err.unreachable");
  return (e as Error).message;
}

function useHashRoute(): string {
  const [h, setH] = useState(location.hash.slice(1) || "/");
  useEffect(() => {
    const f = () => setH(location.hash.slice(1) || "/");
    window.addEventListener("hashchange", f);
    return () => window.removeEventListener("hashchange", f);
  }, []);
  return h;
}

// ---- app --------------------------------------------------------------------
export default function App() {
  const { t } = useI18n();
  const [token, setTok] = useState(getToken());
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [cfg, setCfg] = useState<AppConfig | null>(null);
  const [history, setHistory] = useState<Frame[]>([]);
  const [online, setOnline] = useState(false);
  const [authError, setAuthError] = useState<MsgKey | null>(null);
  const [eventsTick, setEventsTick] = useState(0);
  const route = useHashRoute();

  const logout = useCallback(() => {
    setToken("");
    setTok("");
    setSnap(null);
  }, []);

  useEffect(() => {
    if (!token) return;
    let stop = () => {};
    Promise.all([api.state(), api.config()])
      .then(([s, c]) => {
        setSnap(s);
        setCfg(c);
        stop = connectLive(
          (m) => {
            if (m.type === "state") setSnap(m.data);
            else if (m.type === "frame") {
              setSnap((s) => (s ? { ...s, live: m.data, now: m.data.ts } : s));
              setHistory((h) => [...h.slice(-239), m.data]);
            } else setEventsTick((t) => t + 1);
          },
          setOnline
        );
      })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) {
          setAuthError("err.invalidToken");
          logout();
        } else setAuthError("err.unreachable");
      });
    return () => stop();
  }, [token, logout]);

  if (!token) {
    return (
      <Login
        error={authError ? t(authError) : ""}
        onLogin={(tk) => {
          setToken(tk);
          setAuthError(null);
          setTok(tk);
        }}
      />
    );
  }

  let page;
  const m = route.match(/^\/events\/(\d+)/);
  if (m) page = <EventDetail id={Number(m[1])} />;
  else if (route.startsWith("/events")) page = <Events tick={eventsTick} />;
  else if (route.startsWith("/settings")) page = <Settings cfg={cfg} onLogout={logout} />;
  else page = <Home snap={snap} cfg={cfg} history={history} onSnap={setSnap} />;

  const tab = route.startsWith("/events") ? "events" : route.startsWith("/settings") ? "settings" : "home";
  return (
    <div className="shell">
      <header className="topbar">
        <span className="brand">
          <Logo /> AetherGuard
        </span>
        <span className={`conn ${online ? "up" : "down"}`} title={online ? t("conn.up") : t("conn.down")}>
          {online ? "live" : "offline"}
        </span>
      </header>
      <main>{page}</main>
      <nav className="tabs">
        <a href="#/" className={tab === "home" ? "on" : ""}>
          {t("nav.home")}
        </a>
        <a href="#/events" className={tab === "events" ? "on" : ""}>
          {t("nav.events")}
        </a>
        <a href="#/settings" className={tab === "settings" ? "on" : ""}>
          {t("nav.settings")}
        </a>
      </nav>
    </div>
  );
}

function Logo() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M12 2 4 5v6c0 5 3.4 9.4 8 11 4.6-1.6 8-6 8-11V5z" fill="none" stroke="currentColor" strokeWidth="1.8" />
      <path d="M8.5 12.5a5 5 0 0 1 7 0M10.2 14.5a2.4 2.4 0 0 1 3.6 0" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      <circle cx="12" cy="16.6" r="1" fill="currentColor" />
    </svg>
  );
}

// ---- login ------------------------------------------------------------------
function Login({ onLogin, error }: { onLogin: (t: string) => void; error: string }) {
  const { t } = useI18n();
  const [tok, setTok] = useState("");
  return (
    <div className="login">
      <div className="login-card">
        <div className="login-logo">
          <Logo />
        </div>
        <h1>AetherGuard</h1>
        <p className="muted">{t("login.hint")}</p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (tok.trim()) onLogin(tok.trim());
          }}
        >
          <input
            type="password"
            placeholder={t("login.token")}
            value={tok}
            onChange={(e) => setTok(e.target.value)}
            autoFocus
          />
          <button className="btn primary" type="submit">
            {t("login.submit")}
          </button>
        </form>
        {error && <p className="err">{error}</p>}
        <LanguagePicker />
      </div>
    </div>
  );
}

// ---- home -------------------------------------------------------------------
function Home({
  snap,
  cfg,
  history,
  onSnap,
}: {
  snap: Snapshot | null;
  cfg: AppConfig | null;
  history: Frame[];
  onSnap: (s: Snapshot) => void;
}) {
  const { t } = useI18n();
  const [pinOpen, setPinOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const offset = useRef(0);
  const [, force] = useState(0);

  useEffect(() => {
    if (snap) offset.current = snap.now - Date.now() / 1000;
  }, [snap?.now]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const id = setInterval(() => force((x) => x + 1), 500);
    return () => clearInterval(id);
  }, []);

  if (!snap) return <div className="loading">{t("home.connecting")}</div>;
  const now = Date.now() / 1000 + offset.current;
  const remaining = snap.deadline ? Math.max(0, snap.deadline - now) : null;
  const live = snap.live;

  const doArm = async () => {
    setBusy(true);
    setErr("");
    try {
      onSnap(await api.arm());
    } catch (e) {
      setErr(errText(e, t, { 409: "err.cannotArm" }));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="home">
      <section className={`hero ${STATE_CLS[snap.state]}`}>
        <div className="ring">
          <div className="ring-inner">
            <div className="state-label">{t(`state.${snap.state}` as MsgKey)}</div>
            {remaining !== null && <div className="countdown">{Math.ceil(remaining)}s</div>}
          </div>
        </div>
        <p className="hint">{t(`state.${snap.state}.hint` as MsgKey)}</p>
        {snap.recording && <p className="rec">● REC</p>}
        {snap.state === "disarmed" ? (
          <button className="btn big primary" onClick={doArm} disabled={busy}>
            {t("home.arm")}
          </button>
        ) : (
          <button className="btn big danger" onClick={() => setPinOpen(true)}>
            {t("home.disarm")}
          </button>
        )}
        {err && <p className="err">{err}</p>}
        {snap.event_id && (
          <a className="link" href={`#/events/${snap.event_id}`}>
            {t("home.openEvent")}
          </a>
        )}
      </section>

      <section className="card">
        <div className="card-head">
          <h2>Live</h2>
          <span className="muted">
            {live ? (live.persons === 1 ? t("home.person") : t("home.persons", { n: live.persons })) : t("home.noData")}
          </span>
        </div>
        <div className="zones">
          {(live?.zones ?? cfg?.zones.map((z) => ({ zone: z.name, presence: false, motion: 0, confidence: 0, node_ids: [] })) ?? []).map(
            (z) => (
              <div key={z.zone} className={`zone ${z.presence ? "active" : ""}`}>
                <div className="zone-top">
                  <span className="dot" />
                  <span className="zone-name">{z.zone}</span>
                </div>
                <div className="bar">
                  <div className="bar-fill" style={{ width: `${Math.round(z.motion * 100)}%` }} />
                </div>
                <div className="zone-meta muted">
                  {z.presence ? t("zone.presence") : t("zone.empty")} · {t("zone.nodes")} {z.node_ids.join(", ") || "-"}
                </div>
              </div>
            )
          )}
        </div>
        <Sparkline frames={history} />
      </section>

      <section className="card sensors">
        <h2>{t("sensors.title")}</h2>
        <div className="kv">
          <span>{t("sensors.source")}</span>
          <b>{snap.sensors.source}</b>
          <span>{t("sensors.online")}</span>
          <b className={snap.sensors.offline ? "bad" : ""}>
            {snap.sensors.nodes_online.length}/{snap.sensors.nodes_expected || "?"}
          </b>
          <span>{t("sensors.lastData")}</span>
          <b>
            {snap.sensors.last_frame_age === null ? t("sensors.never") : t("sensors.ago", { s: snap.sensors.last_frame_age })}
          </b>
          <span>{t("sensors.decider")}</span>
          <b>{snap.decider === "none" ? t("sensors.off") : snap.decider}</b>
        </div>
      </section>

      {cfg && cfg.scenarios.length > 0 && <SimPanel scenarios={cfg.scenarios} current={snap.scenario} />}

      {pinOpen && (
        <PinPad
          onClose={() => setPinOpen(false)}
          onDone={(s) => {
            onSnap(s);
            setPinOpen(false);
          }}
        />
      )}
    </div>
  );
}

function Sparkline({ frames }: { frames: Frame[] }) {
  const { t } = useI18n();
  const W = 300;
  const H = 60;
  if (frames.length < 2) return <div className="spark-empty muted">{t("spark.waiting")}</div>;
  const t0 = frames[0].ts;
  const t1 = frames[frames.length - 1].ts;
  const x = (ts: number) => ((ts - t0) / Math.max(t1 - t0, 1)) * W;
  const y = (v: number) => H - 4 - v * (H - 8);
  const d = frames.map((f, i) => `${i ? "L" : "M"}${x(f.ts).toFixed(1)},${y(f.motion).toFixed(1)}`).join("");
  return (
    <div className="spark">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none">
        {frames.map((f, i) =>
          f.presence && i > 0 ? (
            <rect key={i} x={x(frames[i - 1].ts)} y={0} width={Math.max(x(f.ts) - x(frames[i - 1].ts), 1)} height={H} className="pres" />
          ) : null
        )}
        <path d={d} className="line" />
      </svg>
      <div className="spark-legend muted">
        <span>{t("spark.motion", { d: fmtDur(t1 - t0) })}</span>
        <span className="legend-pres">{t("spark.presence")}</span>
      </div>
    </div>
  );
}

function SimPanel({ scenarios, current }: { scenarios: string[]; current: string | null }) {
  const { t, tk } = useI18n();
  return (
    <section className="card">
      <h2>{t("sim.title")}</h2>
      <p className="muted small">{t("sim.hint")}</p>
      <div className="chips">
        {scenarios.map((s) => (
          <button key={s} className={`chip ${s === current ? "on" : ""}`} onClick={() => api.scenario(s)}>
            {tk("scenario.", s)}
          </button>
        ))}
      </div>
    </section>
  );
}

function PinPad({ onClose, onDone }: { onClose: () => void; onDone: (s: Snapshot) => void }) {
  const { t } = useI18n();
  const [pin, setPin] = useState("");
  const [err, setErr] = useState("");
  const submit = async (p: string) => {
    try {
      onDone(await api.disarm(p));
    } catch (e) {
      setErr(errText(e, t, { 403: "err.wrongPin" }));
      setPin("");
    }
  };
  const press = (k: string) => {
    setErr("");
    if (k === "⌫") return setPin((p) => p.slice(0, -1));
    const p = (pin + k).slice(0, 8);
    setPin(p);
  };
  return (
    <div className="modal" onClick={onClose}>
      <div className="pinpad" onClick={(e) => e.stopPropagation()}>
        <h2>{t("pin.title")}</h2>
        <div className="pin-dots">{pin.replace(/./g, "●") || " "}</div>
        {err && <p className="err">{err}</p>}
        <div className="keys">
          {["1", "2", "3", "4", "5", "6", "7", "8", "9", "⌫", "0", "OK"].map((k) => (
            <button
              key={k}
              className={`key ${k === "OK" ? "ok" : ""}`}
              onClick={() => (k === "OK" ? submit(pin) : press(k))}
              disabled={k === "OK" && !pin}
            >
              {k}
            </button>
          ))}
        </div>
        <button className="btn ghost" onClick={onClose}>
          {t("pin.cancel")}
        </button>
      </div>
    </div>
  );
}

// ---- eventi -----------------------------------------------------------------
function Events({ tick }: { tick: number }) {
  const { t, tk } = useI18n();
  const fmt = useFormat();
  const [list, setList] = useState<AgEvent[] | null>(null);
  useEffect(() => {
    api.events().then(setList).catch(() => setList([]));
  }, [tick]);
  if (!list) return <div className="loading">{t("events.loading")}</div>;
  if (!list.length)
    return (
      <div className="empty">
        <h2>{t("events.empty")}</h2>
        <p className="muted">{t("events.emptyHint")}</p>
      </div>
    );
  return (
    <div className="events">
      {list.map((e) => (
        <a key={e.id} href={`#/events/${e.id}`} className={`event-row o-${e.outcome ?? "open"}`}>
          <div>
            <div className="event-title">{e.status === "open" ? t("events.open") : tk("outcome.", e.outcome ?? "")}</div>
            <div className="muted small">
              {fmt.time(e.detected_at)} · {e.zones.join(", ") || t("events.home")} · {e.max_persons}p
            </div>
          </div>
          <div className="event-side">
            {e.decision && <span className="tag">{tk("label.", e.decision.label)}</span>}
            <span className="muted small">{fmtBytes(e.recording_bytes)}</span>
          </div>
        </a>
      ))}
    </div>
  );
}

function EventDetail({ id }: { id: number }) {
  const { t, tk } = useI18n();
  const fmt = useFormat();
  const [ev, setEv] = useState<AgEvent | null>(null);
  const [frames, setFrames] = useState<Frame[] | null>(null);
  const [err, setErr] = useState("");
  const [cursor, setCursor] = useState<number | null>(null);

  useEffect(() => {
    api.event(id).then(setEv).catch((e) => setErr(errText(e, t)));
    api.frames(id).then(setFrames).catch(() => setFrames([]));
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps

  const sel = useMemo(() => (frames && cursor !== null ? frames[cursor] : null), [frames, cursor]);

  if (err) return <div className="empty err">{err}</div>;
  if (!ev) return <div className="loading">{t("event.loading")}</div>;
  const dur = (ev.ended_at ?? Date.now() / 1000) - ev.started_at;

  return (
    <div className="detail">
      <a className="link" href="#/events">
        {t("event.back")}
      </a>
      <h1>{t("event.title", { id: ev.id })}</h1>
      <p className="muted">
        {fmt.time(ev.detected_at)} · {t("event.duration", { d: fmtDur(dur) })} ·{" "}
        {ev.status === "open" ? t("event.inProgress") : tk("outcome.", ev.outcome ?? "")}
      </p>

      <section className="card">
        <div className="kv">
          <span>{t("event.zones")}</span>
          <b>{ev.zones.join(", ") || "-"}</b>
          <span>{t("event.persons")}</span>
          <b>{ev.max_persons}</b>
          <span>{t("event.motion")}</span>
          <b>{Math.round(ev.max_motion * 100)}%</b>
          <span>{t("event.confidence")}</span>
          <b>{Math.round(ev.confidence * 100)}%</b>
          <span>{t("event.kind")}</span>
          <b>{ev.kind === "moving" ? t("event.kind.moving") : t("event.kind.still")}</b>
          <span>{t("event.recording")}</span>
          <b>
            {ev.status === "open"
              ? t("event.recording.live")
              : ev.recording_path
                ? t("event.recording.size", { frames: ev.frames, size: fmtBytes(ev.recording_bytes) })
                : t("event.recording.deleted")}
          </b>
        </div>
      </section>

      {ev.decision && (
        <section className="card">
          <h2>{t("event.decider", { backend: ev.decision.backend })}</h2>
          <div className="kv">
            <span>{t("event.cause")}</span>
            <b>
              {tk("label.", ev.decision.label)} ({Math.round(ev.decision.label_confidence * 100)}%)
            </b>
            <span>{t("event.threat")}</span>
            <b>{Math.round(ev.decision.threat * 100)}%</b>
            <span>{t("event.escalate")}</span>
            <b>{Math.round(ev.decision.escalate * 100)}%</b>
            <span>{t("event.latency")}</span>
            <b>{ev.decision.latency_ms} ms</b>
          </div>
          <details>
            <summary className="muted small">{t("event.stateText")}</summary>
            <p className="small mono">{ev.decision.state_text}</p>
          </details>
        </section>
      )}

      <section className="card">
        <h2>{t("event.replay")}</h2>
        {frames === null ? (
          <p className="muted">{t("event.replay.loading")}</p>
        ) : frames.length < 2 ? (
          <p className="muted">{ev.status === "open" ? t("event.replay.afterClose") : t("event.replay.none")}</p>
        ) : (
          <Timeline frames={frames} detectedAt={ev.detected_at} cursor={cursor} onCursor={setCursor} />
        )}
        {sel && (
          <div className="replay-frame">
            <div className="muted small">{fmt.clock(sel.ts)}</div>
            <div className="zones compact">
              {sel.zones.map((z) => (
                <div key={z.zone} className={`zone ${z.presence ? "active" : ""}`}>
                  <div className="zone-top">
                    <span className="dot" />
                    <span className="zone-name">{z.zone}</span>
                  </div>
                  <div className="bar">
                    <div className="bar-fill" style={{ width: `${Math.round(z.motion * 100)}%` }} />
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {ev.status === "closed" && (
        <button
          className="btn ghost danger-text"
          onClick={async () => {
            await api.deleteEvent(ev.id);
            location.hash = "#/events";
          }}
        >
          {t("event.delete")}
        </button>
      )}
    </div>
  );
}

function Timeline({
  frames,
  detectedAt,
  cursor,
  onCursor,
}: {
  frames: Frame[];
  detectedAt: number;
  cursor: number | null;
  onCursor: (i: number) => void;
}) {
  const { t } = useI18n();
  const fmt = useFormat();
  const W = 320;
  const H = 110;
  const t0 = frames[0].ts;
  const t1 = frames[frames.length - 1].ts;
  const x = (ts: number) => ((ts - t0) / Math.max(t1 - t0, 1)) * W;
  const y = (v: number) => H - 14 - v * (H - 24);
  const d = frames.map((f, i) => `${i ? "L" : "M"}${x(f.ts).toFixed(1)},${y(f.motion).toFixed(1)}`).join("");
  const pick = (clientX: number, el: SVGSVGElement) => {
    const r = el.getBoundingClientRect();
    const ts = t0 + ((clientX - r.left) / r.width) * (t1 - t0);
    let best = 0;
    for (let i = 0; i < frames.length; i++) if (Math.abs(frames[i].ts - ts) < Math.abs(frames[best].ts - ts)) best = i;
    onCursor(best);
  };
  return (
    <div className="timeline">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        preserveAspectRatio="none"
        onPointerDown={(e) => pick(e.clientX, e.currentTarget)}
        onPointerMove={(e) => e.buttons && pick(e.clientX, e.currentTarget)}
      >
        {frames.map((f, i) =>
          f.presence && i > 0 ? (
            <rect key={i} x={x(frames[i - 1].ts)} y={0} width={Math.max(x(f.ts) - x(frames[i - 1].ts), 0.8)} height={H - 12} className="pres" />
          ) : null
        )}
        <line x1={x(detectedAt)} x2={x(detectedAt)} y1={0} y2={H - 12} className="mark" />
        <path d={d} className="line" />
        {cursor !== null && (
          <line x1={x(frames[cursor].ts)} x2={x(frames[cursor].ts)} y1={0} y2={H - 12} className="cursor" />
        )}
      </svg>
      <div className="spark-legend muted small">
        <span>{fmt.clock(t0)}</span>
        <span className="legend-mark">{t("event.detection")}</span>
        <span>{fmt.clock(t1)}</span>
      </div>
    </div>
  );
}

// ---- impostazioni -------------------------------------------------------------
function Settings({ cfg, onLogout }: { cfg: AppConfig | null; onLogout: () => void }) {
  const { t, tk } = useI18n();
  const fmt = useFormat();
  const [msg, setMsg] = useState("");
  const [log, setLog] = useState<LogRow[]>([]);
  useEffect(() => {
    api.log().then(setLog).catch(() => {});
  }, []);
  return (
    <div className="settings">
      <section className="card">
        <h2>{t("settings.language")}</h2>
        <LanguagePicker />
        <p className="muted small">{t("settings.languageHint")}</p>
      </section>

      <section className="card">
        <h2>{t("settings.notifications")}</h2>
        <p className="muted small">{t("settings.notificationsHint")}</p>
        <div className="row">
          <button
            className="btn primary"
            onClick={async () => {
              try {
                const r = await enablePush();
                setMsg(r === "ok" ? t("settings.pushOk") : r === "denied" ? t("err.pushDenied") : t("err.pushUnsupported"));
              } catch (e) {
                setMsg(errText(e, t));
              }
            }}
          >
            {t("settings.enablePush")}
          </button>
          <button
            className="btn ghost"
            onClick={() =>
              api
                .pushTest()
                .then(() => setMsg(t("settings.pushTestSent")))
                .catch((e) => setMsg(errText(e, t)))
            }
          >
            {t("settings.testPush")}
          </button>
        </div>
        {msg && <p className="small">{msg}</p>}
      </section>

      {cfg && (
        <section className="card">
          <h2>{t("settings.config")}</h2>
          <div className="kv">
            <span>{t("settings.exitDelay")}</span>
            <b>{cfg.alarm.exit_delay_s}s</b>
            <span>{t("settings.entryDelay")}</span>
            <b>{cfg.alarm.entry_delay_s}s</b>
            <span>{t("settings.prebuffer")}</span>
            <b>{cfg.recording.prebuffer_s}s</b>
            <span>{t("settings.quota")}</span>
            <b>{cfg.recording.quota_gb} GB</b>
            <span>{t("settings.retention")}</span>
            <b>{t("settings.days", { n: cfg.recording.retention_days })}</b>
            <span>{t("settings.model")}</span>
            <b>
              {cfg.decider.backend} ({cfg.decider.mode})
            </b>
            <span>{t("settings.zones")}</span>
            <b>{cfg.zones.map((z) => z.name).join(", ")}</b>
          </div>
          <p className="muted small">{t("settings.configHint")}</p>
        </section>
      )}

      <section className="card">
        <h2>{t("settings.log")}</h2>
        <div className="log">
          {log.map((r) => (
            <div key={r.id} className="log-row">
              <span className="muted small">{fmt.time(r.ts)}</span>
              <span className="small">
                {tk("log.", r.action)}
                {r.detail && <span className="muted"> · {r.detail}</span>}
              </span>
            </div>
          ))}
        </div>
      </section>

      <button className="btn ghost danger-text" onClick={onLogout}>
        {t("settings.logout")}
      </button>
    </div>
  );
}
