// Client verso AetherGuard Core (stessa origine: l'app è servita dal Core).

export type AlarmState = "disarmed" | "arming" | "armed" | "pending" | "triggered";

export interface ZoneReading {
  zone: string;
  presence: boolean;
  motion: number;
  confidence: number;
  node_ids: number[];
}

export interface Frame {
  ts: number;
  source: string;
  presence: boolean;
  motion_level: string;
  motion: number;
  confidence: number;
  persons: number;
  zones: ZoneReading[];
  nodes_online: number[];
}

export interface Snapshot {
  state: AlarmState;
  since: number;
  deadline: number | null;
  now: number;
  event_id: number | null;
  recording: boolean;
  sensors: {
    source: string;
    connected: boolean;
    last_frame_age: number | null;
    offline: boolean;
    nodes_online: number[];
    nodes_expected: number;
  };
  live: Frame | null;
  decider: string;
  scenario: string | null;
}

export interface Decision {
  backend: string;
  label: string;
  label_confidence: number;
  threat: number;
  escalate: number;
  latency_ms: number;
  state_text: string;
}

export interface AgEvent {
  id: number;
  started_at: number;
  detected_at: number;
  ended_at: number | null;
  status: "open" | "closed";
  outcome: string | null;
  kind: string;
  zones: string[];
  max_persons: number;
  max_motion: number;
  confidence: number;
  decision: Decision | null;
  recording_path: string | null;
  recording_bytes: number;
  frames: number;
}

export interface LogRow {
  id: number;
  ts: number;
  action: string;
  detail: string;
}

export interface AppConfig {
  zones: { name: string; nodes: number[] }[];
  alarm: { exit_delay_s: number; entry_delay_s: number };
  recording: { quota_gb: number; retention_days: number; prebuffer_s: number };
  decider: { backend: string; mode: string };
  source: string;
  scenarios: string[];
  pin_required: boolean;
}

const TOKEN_KEY = "ag_token";

export function getToken(): string {
  try {
    return localStorage.getItem(TOKEN_KEY) || "";
  } catch {
    return "";
  }
}

export function setToken(t: string) {
  try {
    if (t) localStorage.setItem(TOKEN_KEY, t);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage non disponibile */
  }
}

export class ApiError extends Error {
  constructor(public status: number, message: string, public retryAfter: number | null = null) {
    super(message);
  }
}

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await fetch(path, {
    method,
    headers: {
      Authorization: `Bearer ${getToken()}`,
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    let msg = r.statusText;
    try {
      msg = (await r.json()).detail || msg;
    } catch {
      /* corpo non JSON */
    }
    const ra = Number(r.headers.get("Retry-After"));
    throw new ApiError(r.status, msg, Number.isFinite(ra) && ra > 0 ? ra : null);
  }
  return r.json() as Promise<T>;
}

export const api = {
  state: () => req<Snapshot>("GET", "/api/state"),
  config: () => req<AppConfig>("GET", "/api/config"),
  arm: (exit_delay_s?: number) => req<Snapshot>("POST", "/api/arm", { exit_delay_s }),
  disarm: (pin: string) => req<Snapshot>("POST", "/api/disarm", { pin }),
  events: (limit = 50) => req<AgEvent[]>("GET", `/api/events?limit=${limit}`),
  event: (id: number) => req<AgEvent>("GET", `/api/events/${id}`),
  frames: (id: number) => req<Frame[]>("GET", `/api/events/${id}/frames?max_points=800`),
  deleteEvent: (id: number) => req<{ ok: boolean }>("DELETE", `/api/events/${id}`),
  log: () => req<LogRow[]>("GET", "/api/log?limit=100"),
  vapid: () => req<{ public_key: string }>("GET", "/api/push/vapid"),
  subscribe: (sub: PushSubscriptionJSON) => req<{ ok: boolean }>("POST", "/api/push/subscribe", sub),
  pushTest: () => req<{ ok: boolean }>("POST", "/api/push/test"),
  scenario: (scenario: string) => req<{ scenario: string }>("POST", "/api/dev/scenario", { scenario }),
};

export type LiveMsg =
  | { type: "state"; data: Snapshot }
  | { type: "frame"; data: Frame }
  | { type: "event"; data: { id: number; zones: string[]; kind: string } }
  | { type: "event_closed"; data: { id: number; outcome: string } }
  | { type: "decision"; data: Decision & { event_id: number } };

/** WebSocket live con riconnessione automatica. Restituisce la funzione di chiusura. */
export function connectLive(onMsg: (m: LiveMsg) => void, onStatus: (up: boolean) => void): () => void {
  let ws: WebSocket | null = null;
  let closed = false;
  let retry = 1000;
  let timer: number | undefined;

  const open = () => {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws/live`);
    ws.onopen = () => {
      ws?.send(JSON.stringify({ token: getToken() }));
      retry = 1000;
      onStatus(true);
    };
    ws.onmessage = (e) => {
      try {
        onMsg(JSON.parse(e.data));
      } catch {
        /* messaggio malformato */
      }
    };
    ws.onclose = () => {
      onStatus(false);
      if (!closed) {
        timer = window.setTimeout(open, retry);
        retry = Math.min(retry * 2, 15000);
      }
    };
  };
  open();
  return () => {
    closed = true;
    window.clearTimeout(timer);
    ws?.close();
  };
}

// ---- Web Push --------------------------------------------------------------
function b64ToBytes(b64: string): Uint8Array {
  const pad = "=".repeat((4 - (b64.length % 4)) % 4);
  const raw = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}

/** "ok" oppure un codice d'errore che l'app traduce. */
export async function enablePush(): Promise<"ok" | "unsupported" | "denied"> {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    return "unsupported";
  }
  const perm = await Notification.requestPermission();
  if (perm !== "granted") return "denied";
  const reg = await navigator.serviceWorker.ready;
  const { public_key } = await api.vapid();
  let sub = await reg.pushManager.getSubscription();
  if (!sub) {
    sub = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: b64ToBytes(public_key),
    });
  }
  await api.subscribe(sub.toJSON());
  return "ok";
}
