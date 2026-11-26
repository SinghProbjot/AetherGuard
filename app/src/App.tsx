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

// ---- utilità ----------------------------------------------------------------
const STATE_INFO: Record<AlarmState, { label: string; hint: string; cls: string }> = {
  disarmed: { label: "Disinserito", hint: "Solo visione live, nessuna registrazione", cls: "s-off" },
  arming: { label: "Inserimento…", hint: "Hai tempo per uscire", cls: "s-arming" },
  armed: { label: "Inserito", hint: "Casa sorvegliata", cls: "s-on" },
  pending: { label: "Presenza rilevata", hint: "Disinserisci ora se sei tu", cls: "s-pending" },
  triggered: { label: "ALLARME", hint: "Qualcuno è in casa · registrazione in corso", cls: "s-alarm" },
};

const OUTCOME: Record<string, string> = {
  triggered: "Allarme scattato",
  disarmed_in_delay: "Disinserito in tempo",
  disarmed: "Disinserito",
  filtered: "Filtrato dal modello",
  cleared: "Concluso",
  restart: "Interrotto (riavvio)",
  shutdown: "Interrotto (spegnimento)",
};

const LABEL_IT: Record<string, string> = {
  intruder: "Intruso",
  pet: "Animale",
  environment: "Disturbo ambientale",
  sensor_fault: "Guasto sensori",
};

const fmtTime = (ts: number) =>
  new Date(ts * 1000).toLocaleString("it-IT", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
const fmtClock = (ts: number) =>
  new Date(ts * 1000).toLocaleTimeString("it-IT", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const fmtBytes = (b: number) =>
  b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : b > 1e3 ? `${(b / 1e3).toFixed(0)} kB` : `${b} B`;
const fmtDur = (s: number) => (s >= 60 ? `${Math.floor(s / 60)}m ${Math.round(s % 60)}s` : `${Math.round(s)}s`);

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
  const [token, setTok] = useState(getToken());
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [cfg, setCfg] = useState<AppConfig | null>(null);
  const [history, setHistory] = useState<Frame[]>([]);
  const [online, setOnline] = useState(false);
  const [authError, setAuthError] = useState("");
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
          setAuthError("Token non valido");
          logout();
        } else setAuthError("Server non raggiungibile");
      });
    return () => stop();
  }, [token, logout]);

  if (!token) {
    return (
      <Login
        error={authError}
        onLogin={(t) => {
          setToken(t);
          setAuthError("");
          setTok(t);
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
        <span className={`conn ${online ? "up" : "down"}`} title={online ? "Live connesso" : "Live disconnesso"}>
          {online ? "live" : "offline"}
        </span>
      </header>
      <main>{page}</main>
      <nav className="tabs">
        <a href="#/" className={tab === "home" ? "on" : ""}>
          Casa
        </a>
        <a href="#/events" className={tab === "events" ? "on" : ""}>
          Eventi
        </a>
        <a href="#/settings" className={tab === "settings" ? "on" : ""}>
          Impostazioni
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
  const [t, setT] = useState("");
  return (
    <div className="login">
      <div className="login-card">
        <div className="login-logo">
          <Logo />
        </div>
        <h1>AetherGuard</h1>
        <p className="muted">Inserisci il token del server di casa (server.token in config.toml).</p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (t.trim()) onLogin(t.trim());
          }}
        >
          <input type="password" placeholder="Token" value={t} onChange={(e) => setT(e.target.value)} autoFocus />
          <button className="btn primary" type="submit">
            Entra
          </button>
        </form>
        {error && <p className="err">{error}</p>}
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
  const [pinOpen, setPinOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const offset = useRef(0);
  const [, force] = useState(0);

  useEffect(() => {
    if (snap) offset.current = snap.now - Date.now() / 1000;
  }, [snap?.now]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const t = setInterval(() => force((x) => x + 1), 500);
    return () => clearInterval(t);
  }, []);

  if (!snap) return <div className="loading">Connessione al server…</div>;
  const info = STATE_INFO[snap.state];
  const now = Date.now() / 1000 + offset.current;
  const remaining = snap.deadline ? Math.max(0, snap.deadline - now) : null;
  const live = snap.live;

  const doArm = async () => {
    setBusy(true);
    setErr("");
    try {
      onSnap(await api.arm());
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="home">
      <section className={`hero ${info.cls}`}>
        <div className="ring">
          <div className="ring-inner">
            <div className="state-label">{info.label}</div>
            {remaining !== null && <div className="countdown">{Math.ceil(remaining)}s</div>}
          </div>
        </div>
        <p className="hint">{info.hint}</p>
        {snap.recording && <p className="rec">● REC</p>}
        {snap.state === "disarmed" ? (
          <button className="btn big primary" onClick={doArm} disabled={busy}>
            Inserisci allarme
          </button>
        ) : (
          <button className="btn big danger" onClick={() => setPinOpen(true)}>
            Disinserisci
          </button>
        )}
        {err && <p className="err">{err}</p>}
        {snap.event_id && (
          <a className="link" href={`#/events/${snap.event_id}`}>
            Apri evento in corso →
          </a>
        )}
      </section>

      <section className="card">
        <div className="card-head">
          <h2>Live</h2>
          <span className="muted">
            {live ? `${live.persons} ${live.persons === 1 ? "persona" : "persone"}` : "nessun dato"}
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
                  {z.presence ? "presenza" : "vuota"} · nodi {z.node_ids.join(", ") || "-"}
                </div>
              </div>
            )
          )}
        </div>
        <Sparkline frames={history} />
      </section>

      <section className="card sensors">
        <h2>Sensori</h2>
        <div className="kv">
          <span>Sorgente</span>
          <b>{snap.sensors.source}</b>
          <span>Nodi online</span>
          <b className={snap.sensors.offline ? "bad" : ""}>
            {snap.sensors.nodes_online.length}/{snap.sensors.nodes_expected || "?"}
          </b>
          <span>Ultimo dato</span>
          <b>{snap.sensors.last_frame_age === null ? "mai" : `${snap.sensors.last_frame_age}s fa`}</b>
          <span>Modello decisionale</span>
          <b>{snap.decider === "none" ? "spento" : snap.decider}</b>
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
  const W = 300;
  const H = 60;
  if (frames.length < 2) return <div className="spark-empty muted">In attesa di dati live…</div>;
  const t0 = frames[0].ts;
  const t1 = frames[frames.length - 1].ts;
  const x = (t: number) => ((t - t0) / Math.max(t1 - t0, 1)) * W;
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
        <span>movimento ultimi {fmtDur(t1 - t0)}</span>
        <span className="legend-pres">presenza</span>
      </div>
    </div>
  );
}

function SimPanel({ scenarios, current }: { scenarios: string[]; current: string | null }) {
  const names: Record<string, string> = {
    empty: "Casa vuota",
    intruder: "Intruso",
    pet: "Animale",
    noise: "Rumore",
    owner_return: "Rientro",
    offline: "Sensori offline",
  };
  return (
    <section className="card">
      <h2>Simulatore</h2>
      <p className="muted small">Dati finti finché i nodi ESP32 non sono installati.</p>
      <div className="chips">
        {scenarios.map((s) => (
          <button key={s} className={`chip ${s === current ? "on" : ""}`} onClick={() => api.scenario(s)}>
            {names[s] ?? s}
          </button>
        ))}
      </div>
    </section>
  );
}

function PinPad({ onClose, onDone }: { onClose: () => void; onDone: (s: Snapshot) => void }) {
  const [pin, setPin] = useState("");
  const [err, setErr] = useState("");
  const submit = async (p: string) => {
    try {
      onDone(await api.disarm(p));
    } catch (e) {
      setErr((e as Error).message);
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
        <h2>PIN di disinserimento</h2>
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
          Annulla
        </button>
      </div>
    </div>
  );
}

// ---- eventi -----------------------------------------------------------------
function Events({ tick }: { tick: number }) {
  const [list, setList] = useState<AgEvent[] | null>(null);
  useEffect(() => {
    api.events().then(setList).catch(() => setList([]));
  }, [tick]);
  if (!list) return <div className="loading">Carico eventi…</div>;
  if (!list.length)
    return (
      <div className="empty">
        <h2>Nessun evento</h2>
        <p className="muted">Gli eventi compaiono quando l'allarme è inserito e qualcuno viene rilevato.</p>
      </div>
    );
  return (
    <div className="events">
      {list.map((e) => (
        <a key={e.id} href={`#/events/${e.id}`} className={`event-row o-${e.outcome ?? "open"}`}>
          <div>
            <div className="event-title">
              {e.status === "open" ? "In corso" : OUTCOME[e.outcome ?? ""] ?? e.outcome}
            </div>
            <div className="muted small">
              {fmtTime(e.detected_at)} · {e.zones.join(", ") || "casa"} · {e.max_persons}p
            </div>
          </div>
          <div className="event-side">
            {e.decision && <span className="tag">{LABEL_IT[e.decision.label] ?? e.decision.label}</span>}
            <span className="muted small">{fmtBytes(e.recording_bytes)}</span>
          </div>
        </a>
      ))}
    </div>
  );
}

function EventDetail({ id }: { id: number }) {
  const [ev, setEv] = useState<AgEvent | null>(null);
  const [frames, setFrames] = useState<Frame[] | null>(null);
  const [err, setErr] = useState("");
  const [cursor, setCursor] = useState<number | null>(null);

  useEffect(() => {
    api.event(id).then(setEv).catch((e) => setErr(e.message));
    api.frames(id).then(setFrames).catch(() => setFrames([]));
  }, [id]);

  const sel = useMemo(() => (frames && cursor !== null ? frames[cursor] : null), [frames, cursor]);

  if (err) return <div className="empty err">{err}</div>;
  if (!ev) return <div className="loading">Carico…</div>;
  const dur = (ev.ended_at ?? Date.now() / 1000) - ev.started_at;

  return (
    <div className="detail">
      <a className="link" href="#/events">
        ← Eventi
      </a>
      <h1>Evento #{ev.id}</h1>
      <p className="muted">
        {fmtTime(ev.detected_at)} · durata {fmtDur(dur)} ·{" "}
        {ev.status === "open" ? "in corso" : OUTCOME[ev.outcome ?? ""] ?? ev.outcome}
      </p>

      <section className="card">
        <div className="kv">
          <span>Zone</span>
          <b>{ev.zones.join(", ") || "-"}</b>
          <span>Persone (max)</span>
          <b>{ev.max_persons}</b>
          <span>Movimento (picco)</span>
          <b>{Math.round(ev.max_motion * 100)}%</b>
          <span>Confidenza</span>
          <b>{Math.round(ev.confidence * 100)}%</b>
          <span>Tipo</span>
          <b>{ev.kind === "moving" ? "movimento" : "presenza ferma"}</b>
          <span>Registrazione</span>
          <b>
            {ev.status === "open"
              ? "in corso…"
              : ev.recording_path
                ? `${ev.frames} frame · ${fmtBytes(ev.recording_bytes)}`
                : "cancellata (retention)"}
          </b>
        </div>
      </section>

      {ev.decision && (
        <section className="card">
          <h2>Modello decisionale ({ev.decision.backend})</h2>
          <div className="kv">
            <span>Causa</span>
            <b>
              {LABEL_IT[ev.decision.label] ?? ev.decision.label} ({Math.round(ev.decision.label_confidence * 100)}%)
            </b>
            <span>Minaccia</span>
            <b>{Math.round(ev.decision.threat * 100)}%</b>
            <span>Avvisare subito</span>
            <b>{Math.round(ev.decision.escalate * 100)}%</b>
            <span>Latenza</span>
            <b>{ev.decision.latency_ms} ms</b>
          </div>
          <details>
            <summary className="muted small">Descrizione passata al modello</summary>
            <p className="small mono">{ev.decision.state_text}</p>
          </details>
        </section>
      )}

      <section className="card">
        <h2>Replay</h2>
        {frames === null ? (
          <p className="muted">Carico registrazione…</p>
        ) : frames.length < 2 ? (
          <p className="muted">
            {ev.status === "open" ? "Disponibile a evento concluso." : "Nessun dato registrato."}
          </p>
        ) : (
          <Timeline frames={frames} detectedAt={ev.detected_at} cursor={cursor} onCursor={setCursor} />
        )}
        {sel && (
          <div className="replay-frame">
            <div className="muted small">{fmtClock(sel.ts)}</div>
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
          Elimina evento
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
  const W = 320;
  const H = 110;
  const t0 = frames[0].ts;
  const t1 = frames[frames.length - 1].ts;
  const x = (t: number) => ((t - t0) / Math.max(t1 - t0, 1)) * W;
  const y = (v: number) => H - 14 - v * (H - 24);
  const d = frames.map((f, i) => `${i ? "L" : "M"}${x(f.ts).toFixed(1)},${y(f.motion).toFixed(1)}`).join("");
  const pick = (clientX: number, el: SVGSVGElement) => {
    const r = el.getBoundingClientRect();
    const t = t0 + ((clientX - r.left) / r.width) * (t1 - t0);
    let best = 0;
    for (let i = 0; i < frames.length; i++) if (Math.abs(frames[i].ts - t) < Math.abs(frames[best].ts - t)) best = i;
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
        <span>{fmtClock(t0)}</span>
        <span className="legend-mark">rilevamento</span>
        <span>{fmtClock(t1)}</span>
      </div>
    </div>
  );
}

// ---- impostazioni -------------------------------------------------------------
function Settings({ cfg, onLogout }: { cfg: AppConfig | null; onLogout: () => void }) {
  const [msg, setMsg] = useState("");
  const [log, setLog] = useState<LogRow[]>([]);
  useEffect(() => {
    api.log().then(setLog).catch(() => {});
  }, []);
  return (
    <div className="settings">
      <section className="card">
        <h2>Notifiche</h2>
        <p className="muted small">
          Su iPhone: Condividi → "Aggiungi alla schermata Home", poi apri AetherGuard dall'icona e attiva qui.
        </p>
        <div className="row">
          <button
            className="btn primary"
            onClick={async () => {
              try {
                const r = await enablePush();
                setMsg(r === "ok" ? "Notifiche attive su questo dispositivo." : r);
              } catch (e) {
                setMsg((e as Error).message);
              }
            }}
          >
            Attiva notifiche
          </button>
          <button className="btn ghost" onClick={() => api.pushTest().then(() => setMsg("Notifica di prova inviata."))}>
            Prova
          </button>
        </div>
        {msg && <p className="small">{msg}</p>}
      </section>

      {cfg && (
        <section className="card">
          <h2>Configurazione</h2>
          <div className="kv">
            <span>Ritardo uscita</span>
            <b>{cfg.alarm.exit_delay_s}s</b>
            <span>Ritardo ingresso</span>
            <b>{cfg.alarm.entry_delay_s}s</b>
            <span>Pre-registrazione</span>
            <b>{cfg.recording.prebuffer_s}s</b>
            <span>Spazio massimo</span>
            <b>{cfg.recording.quota_gb} GB</b>
            <span>Conservazione</span>
            <b>{cfg.recording.retention_days} giorni</b>
            <span>Modello</span>
            <b>
              {cfg.decider.backend} ({cfg.decider.mode})
            </b>
            <span>Zone</span>
            <b>{cfg.zones.map((z) => z.name).join(", ")}</b>
          </div>
          <p className="muted small">Si modifica in server/config.toml sul server.</p>
        </section>
      )}

      <section className="card">
        <h2>Registro</h2>
        <div className="log">
          {log.map((r) => (
            <div key={r.id} className="log-row">
              <span className="muted small">{fmtTime(r.ts)}</span>
              <span className="small">{r.detail || r.action}</span>
            </div>
          ))}
        </div>
      </section>

      <button className="btn ghost danger-text" onClick={onLogout}>
        Esci da questo dispositivo
      </button>
    </div>
  );
}
