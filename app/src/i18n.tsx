// Traduzioni dell'app. Per aggiungere una lingua: un nuovo dizionario con le stesse chiavi di `en`
// (TypeScript segnala quelle mancanti) e una voce in LANGUAGES.
import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";

const en = {
  // stati allarme
  "state.disarmed": "Disarmed",
  "state.disarmed.hint": "Live view only, nothing is recorded",
  "state.arming": "Arming…",
  "state.arming.hint": "You have time to leave",
  "state.armed": "Armed",
  "state.armed.hint": "The house is protected",
  "state.pending": "Presence detected",
  "state.pending.hint": "Disarm now if it is you",
  "state.triggered": "ALARM",
  "state.triggered.hint": "Someone is in the house · recording",
  // esiti eventi
  "outcome.triggered": "Alarm triggered",
  "outcome.disarmed_in_delay": "Disarmed in time",
  "outcome.disarmed": "Disarmed",
  "outcome.filtered": "Filtered by the model",
  "outcome.cleared": "Ended",
  "outcome.restart": "Interrupted (restart)",
  "outcome.shutdown": "Interrupted (shutdown)",
  // cause dal modello
  "label.intruder": "Intruder",
  "label.pet": "Pet",
  "label.environment": "Environmental disturbance",
  "label.sensor_fault": "Sensor fault",
  // scenari simulatore
  "scenario.empty": "Empty house",
  "scenario.intruder": "Intruder",
  "scenario.pet": "Pet",
  "scenario.noise": "Noise",
  "scenario.owner_return": "Owner returns",
  "scenario.offline": "Sensors offline",
  // registro
  "log.disarmed": "Disarmed",
  "log.arming": "Arming",
  "log.armed": "Armed",
  "log.pending": "Presence detected",
  "log.triggered": "Alarm triggered",
  "log.pin_fail": "Wrong PIN",
  "log.restore": "State restored after restart",
  "log.sensors_offline": "Sensors offline",
  "log.sensors_online": "Sensors back online",
  // shell
  "nav.home": "Home",
  "nav.events": "Events",
  "nav.settings": "Settings",
  "conn.up": "Live connected",
  "conn.down": "Live disconnected",
  // login
  "login.hint": "Enter the token of your home server (server.token in config.toml).",
  "login.token": "Token",
  "login.submit": "Sign in",
  // home
  "home.connecting": "Connecting to the server…",
  "home.arm": "Arm alarm",
  "home.disarm": "Disarm",
  "home.openEvent": "Open current event →",
  "home.persons": "{n} persons",
  "home.person": "1 person",
  "home.noData": "no data",
  "zone.presence": "presence",
  "zone.empty": "empty",
  "zone.nodes": "nodes",
  "sensors.title": "Sensors",
  "sensors.source": "Source",
  "sensors.online": "Nodes online",
  "sensors.lastData": "Last data",
  "sensors.never": "never",
  "sensors.ago": "{s}s ago",
  "sensors.decider": "Decision model",
  "sensors.off": "off",
  "spark.waiting": "Waiting for live data…",
  "spark.motion": "motion, last {d}",
  "spark.presence": "presence",
  "sim.title": "Simulator",
  "sim.hint": "Fake data until the ESP32 nodes are installed.",
  // pin
  "pin.title": "Disarm PIN",
  "pin.cancel": "Cancel",
  // eventi
  "events.loading": "Loading events…",
  "events.empty": "No events",
  "events.emptyHint": "Events appear when the alarm is armed and someone is detected.",
  "events.open": "In progress",
  "events.home": "home",
  "event.back": "← Events",
  "event.title": "Event #{id}",
  "event.loading": "Loading…",
  "event.duration": "duration {d}",
  "event.inProgress": "in progress",
  "event.zones": "Zones",
  "event.persons": "Persons (max)",
  "event.motion": "Motion (peak)",
  "event.confidence": "Confidence",
  "event.kind": "Type",
  "event.kind.moving": "movement",
  "event.kind.still": "still presence",
  "event.recording": "Recording",
  "event.recording.live": "in progress…",
  "event.recording.size": "{frames} frames · {size}",
  "event.recording.deleted": "deleted (retention)",
  "event.decider": "Decision model ({backend})",
  "event.cause": "Cause",
  "event.threat": "Threat",
  "event.escalate": "Alert immediately",
  "event.latency": "Latency",
  "event.stateText": "Description given to the model",
  "event.replay": "Replay",
  "event.replay.loading": "Loading recording…",
  "event.replay.afterClose": "Available when the event has ended.",
  "event.replay.none": "No data recorded.",
  "event.detection": "detection",
  "event.delete": "Delete event",
  // impostazioni
  "settings.language": "Language",
  "settings.languageHint": "Applies to this device. Notification language is set on the server (server.language).",
  "settings.notifications": "Notifications",
  "settings.notificationsHint": "On iPhone: Share → \"Add to Home Screen\", then open AetherGuard from the icon and enable here.",
  "settings.enablePush": "Enable notifications",
  "settings.testPush": "Test",
  "settings.pushOk": "Notifications are active on this device.",
  "settings.pushTestSent": "Test notification sent.",
  "settings.config": "Configuration",
  "settings.exitDelay": "Exit delay",
  "settings.entryDelay": "Entry delay",
  "settings.prebuffer": "Pre-recording",
  "settings.quota": "Maximum space",
  "settings.retention": "Retention",
  "settings.days": "{n} days",
  "settings.model": "Model",
  "settings.zones": "Zones",
  "settings.configHint": "Edit server/config.toml on the server to change these.",
  "settings.log": "Log",
  "settings.logout": "Sign out of this device",
  // errori
  "err.invalidToken": "Invalid token",
  "err.unreachable": "Server unreachable",
  "err.wrongPin": "Wrong PIN",
  "err.locked": "Too many attempts, retry in {s}s",
  "err.cannotArm": "The alarm cannot be armed right now",
  "err.pushUnsupported":
    "This browser does not support push notifications. On iPhone: add the app to the Home Screen (iOS 16.4+) and open it from there.",
  "err.pushDenied": "Notification permission denied.",
  "err.pushNotConfigured": "Web Push is not configured on the server.",
};

export type MsgKey = keyof typeof en;
type Dict = Record<MsgKey, string>;

const it: Dict = {
  "state.disarmed": "Disinserito",
  "state.disarmed.hint": "Solo visione live, nessuna registrazione",
  "state.arming": "Inserimento…",
  "state.arming.hint": "Hai tempo per uscire",
  "state.armed": "Inserito",
  "state.armed.hint": "Casa sorvegliata",
  "state.pending": "Presenza rilevata",
  "state.pending.hint": "Disinserisci ora se sei tu",
  "state.triggered": "ALLARME",
  "state.triggered.hint": "Qualcuno è in casa · registrazione in corso",
  "outcome.triggered": "Allarme scattato",
  "outcome.disarmed_in_delay": "Disinserito in tempo",
  "outcome.disarmed": "Disinserito",
  "outcome.filtered": "Filtrato dal modello",
  "outcome.cleared": "Concluso",
  "outcome.restart": "Interrotto (riavvio)",
  "outcome.shutdown": "Interrotto (spegnimento)",
  "label.intruder": "Intruso",
  "label.pet": "Animale",
  "label.environment": "Disturbo ambientale",
  "label.sensor_fault": "Guasto sensori",
  "scenario.empty": "Casa vuota",
  "scenario.intruder": "Intruso",
  "scenario.pet": "Animale",
  "scenario.noise": "Rumore",
  "scenario.owner_return": "Rientro",
  "scenario.offline": "Sensori offline",
  "log.disarmed": "Disinserito",
  "log.arming": "Inserimento",
  "log.armed": "Inserito",
  "log.pending": "Presenza rilevata",
  "log.triggered": "Allarme scattato",
  "log.pin_fail": "PIN errato",
  "log.restore": "Stato ripristinato dopo un riavvio",
  "log.sensors_offline": "Sensori offline",
  "log.sensors_online": "Sensori di nuovo online",
  "nav.home": "Casa",
  "nav.events": "Eventi",
  "nav.settings": "Impostazioni",
  "conn.up": "Live connesso",
  "conn.down": "Live disconnesso",
  "login.hint": "Inserisci il token del server di casa (server.token in config.toml).",
  "login.token": "Token",
  "login.submit": "Entra",
  "home.connecting": "Connessione al server…",
  "home.arm": "Inserisci allarme",
  "home.disarm": "Disinserisci",
  "home.openEvent": "Apri evento in corso →",
  "home.persons": "{n} persone",
  "home.person": "1 persona",
  "home.noData": "nessun dato",
  "zone.presence": "presenza",
  "zone.empty": "vuota",
  "zone.nodes": "nodi",
  "sensors.title": "Sensori",
  "sensors.source": "Sorgente",
  "sensors.online": "Nodi online",
  "sensors.lastData": "Ultimo dato",
  "sensors.never": "mai",
  "sensors.ago": "{s}s fa",
  "sensors.decider": "Modello decisionale",
  "sensors.off": "spento",
  "spark.waiting": "In attesa di dati live…",
  "spark.motion": "movimento ultimi {d}",
  "spark.presence": "presenza",
  "sim.title": "Simulatore",
  "sim.hint": "Dati finti finché i nodi ESP32 non sono installati.",
  "pin.title": "PIN di disinserimento",
  "pin.cancel": "Annulla",
  "events.loading": "Carico eventi…",
  "events.empty": "Nessun evento",
  "events.emptyHint": "Gli eventi compaiono quando l'allarme è inserito e qualcuno viene rilevato.",
  "events.open": "In corso",
  "events.home": "casa",
  "event.back": "← Eventi",
  "event.title": "Evento #{id}",
  "event.loading": "Carico…",
  "event.duration": "durata {d}",
  "event.inProgress": "in corso",
  "event.zones": "Zone",
  "event.persons": "Persone (max)",
  "event.motion": "Movimento (picco)",
  "event.confidence": "Confidenza",
  "event.kind": "Tipo",
  "event.kind.moving": "movimento",
  "event.kind.still": "presenza ferma",
  "event.recording": "Registrazione",
  "event.recording.live": "in corso…",
  "event.recording.size": "{frames} frame · {size}",
  "event.recording.deleted": "cancellata (retention)",
  "event.decider": "Modello decisionale ({backend})",
  "event.cause": "Causa",
  "event.threat": "Minaccia",
  "event.escalate": "Avvisare subito",
  "event.latency": "Latenza",
  "event.stateText": "Descrizione passata al modello",
  "event.replay": "Replay",
  "event.replay.loading": "Carico registrazione…",
  "event.replay.afterClose": "Disponibile a evento concluso.",
  "event.replay.none": "Nessun dato registrato.",
  "event.detection": "rilevamento",
  "event.delete": "Elimina evento",
  "settings.language": "Lingua",
  "settings.languageHint": "Vale per questo dispositivo. La lingua delle notifiche si imposta sul server (server.language).",
  "settings.notifications": "Notifiche",
  "settings.notificationsHint": "Su iPhone: Condividi → \"Aggiungi alla schermata Home\", poi apri AetherGuard dall'icona e attiva qui.",
  "settings.enablePush": "Attiva notifiche",
  "settings.testPush": "Prova",
  "settings.pushOk": "Notifiche attive su questo dispositivo.",
  "settings.pushTestSent": "Notifica di prova inviata.",
  "settings.config": "Configurazione",
  "settings.exitDelay": "Ritardo uscita",
  "settings.entryDelay": "Ritardo ingresso",
  "settings.prebuffer": "Pre-registrazione",
  "settings.quota": "Spazio massimo",
  "settings.retention": "Conservazione",
  "settings.days": "{n} giorni",
  "settings.model": "Modello",
  "settings.zones": "Zone",
  "settings.configHint": "Si modifica in server/config.toml sul server.",
  "settings.log": "Registro",
  "settings.logout": "Esci da questo dispositivo",
  "err.invalidToken": "Token non valido",
  "err.unreachable": "Server non raggiungibile",
  "err.wrongPin": "PIN errato",
  "err.locked": "Troppi tentativi, riprova tra {s}s",
  "err.cannotArm": "In questo momento l'allarme non si può inserire",
  "err.pushUnsupported":
    "Questo browser non supporta le notifiche push. Su iPhone: aggiungi l'app alla schermata Home (iOS 16.4+) e aprila da lì.",
  "err.pushDenied": "Permesso notifiche negato.",
  "err.pushNotConfigured": "Web Push non configurato sul server.",
};

export const LANGUAGES = [
  { code: "en", name: "English", locale: "en-GB", dict: en as Dict },
  { code: "it", name: "Italiano", locale: "it-IT", dict: it },
] as const;
export type Lang = (typeof LANGUAGES)[number]["code"];

const STORAGE_KEY = "ag_lang";

function initialLang(): Lang {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (LANGUAGES.some((l) => l.code === saved)) return saved as Lang;
  } catch {
    /* storage non disponibile */
  }
  for (const pref of navigator.languages ?? [navigator.language]) {
    const code = pref.slice(0, 2).toLowerCase();
    if (LANGUAGES.some((l) => l.code === code)) return code as Lang;
  }
  return "en";
}

export type T = (key: MsgKey, params?: Record<string, string | number>) => string;

interface I18n {
  lang: Lang;
  locale: string;
  setLang: (l: Lang) => void;
  t: T;
  /** Traduce una chiave dinamica (es. "outcome." + valore dal server), con ripiego sul valore grezzo. */
  tk: (prefix: string, value: string) => string;
}

const Ctx = createContext<I18n | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(initialLang);
  const entry = LANGUAGES.find((l) => l.code === lang)!;

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    try {
      localStorage.setItem(STORAGE_KEY, l);
    } catch {
      /* storage non disponibile */
    }
  }, []);

  const value = useMemo<I18n>(() => {
    const t: T = (key, params) => {
      let s = entry.dict[key] ?? en[key] ?? key;
      if (params) for (const [k, v] of Object.entries(params)) s = s.replace(`{${k}}`, String(v));
      return s;
    };
    const tk = (prefix: string, v: string) => {
      const key = `${prefix}${v}` as MsgKey;
      return key in entry.dict ? t(key) : v;
    };
    return { lang, locale: entry.locale, setLang, t, tk };
  }, [lang, entry, setLang]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useI18n(): I18n {
  const v = useContext(Ctx);
  if (!v) throw new Error("useI18n fuori da I18nProvider");
  return v;
}

export function LanguagePicker() {
  const { lang, setLang } = useI18n();
  return (
    <div className="lang-picker" role="radiogroup">
      {LANGUAGES.map((l) => (
        <button
          key={l.code}
          type="button"
          role="radio"
          aria-checked={l.code === lang}
          className={`chip ${l.code === lang ? "on" : ""}`}
          onClick={() => setLang(l.code)}
        >
          {l.name}
        </button>
      ))}
    </div>
  );
}
