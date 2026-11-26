# 01 · Architecture

<p align="center">
  <img src="assets/architecture.svg" alt="AetherGuard system architecture" width="100%">
</p>

AetherGuard is split into four parts that talk over well defined interfaces:

| Part | Runs on | Responsibility |
|---|---|---|
| **Sensing nodes** | ESP32-S3 modules in the rooms | Measure the WiFi channel and stream CSI frames |
| **RuView** | Home server, Docker | Turn CSI into presence, motion and person count |
| **AetherGuard Core** | Home server, Docker | Alarm logic, recording, decisions, notifications, API |
| **AetherGuard app** | Phone or desktop browser | Control, live view, history, alerts |

AetherGuard never modifies RuView. It consumes its public WebSocket stream through a single adapter,
so upstream updates only ever touch one file.

## 1 · Sensing

### Why WiFi

Every time a person moves, the WiFi signal bouncing around the house changes in a measurable way.
Standard devices only report the overall signal strength, which is too coarse. ESP32-S3 chips expose the
**Channel State Information** (CSI): amplitude and phase for each of the 64 subcarriers, many times per
second. That is enough to detect presence and motion reliably, including through interior walls.

### Roles in the house

| Device | Role |
|---|---|
| Home router (TIM fiber modem) | Transmitter. It keeps doing its normal job; nothing is installed on it. |
| ESP32-S3 node, one per room or area | Receiver. Connects to the home WiFi, measures CSI, sends frames over UDP. |
| Raspberry Pi 5 | Receives the frames, runs RuView and AetherGuard Core. |

### What RuView provides, and how AetherGuard uses it

| Signal | Reliability according to RuView documentation | Use in AetherGuard |
|---|---|---|
| Presence | Good, about 82 % on held out tests | **Main alarm trigger** |
| Motion intensity | Good | Trigger and event intensity |
| Person count | Fair | Shown in alerts and events |
| Fall detection | Experimental | Not used yet |
| Live body pose | Not validated | Never used as a trigger |
| Breathing and heart rate | Research | Not used |

## 2 · AetherGuard Core

A Python 3.12+ service built on FastAPI and asyncio. Every module is small, has one job and is covered
by tests.

```
 RuView stream ─► Source adapter ─► Intrusion detector ─► Alarm state machine
                                                              │
                     ┌──────────────────┬────────────────────┼───────────────────┐
                     ▼                  ▼                    ▼                   ▼
                  Recorder        Decision layer          Notifier              API
                     │                  │                    │                   │
                     ▼                  ▼                    ▼                   ▼
               SSD storage      Laya (local) or JEV     Web Push, ntfy     REST, WebSocket, app
```

### Source adapter · `sources/`

* `ruview.py` connects to `ws://<ruview>/ws/sensing` with a Bearer token, reconnects with exponential
  backoff and converts each `sensing_update` message into a normalized `SensingFrame`
  (timestamp, presence, motion 0 to 1, confidence, persons, per zone readings, nodes online).
* `simulator.py` produces messages in the exact RuView format and sends them through the same parser,
  so the whole chain can be tested without hardware.

Zones are configured as groups of node ids, for example *Living room = nodes 1 and 2*.

### Intrusion detector · `detector.py`

A single frame with presence is never enough. The detector fires only when:

* presence is reported with at least `min_confidence`, in a zone that is not ignored, and
* motion above `min_motion` lasts for `confirm_s` seconds, or still presence lasts for `still_confirm_s`,
* with gaps no longer than `max_gap_s`.

This removes flicker, isolated spikes and short disturbances.

### Alarm state machine · `alarm.py`

<p align="center">
  <img src="assets/state-machine.svg" alt="Alarm state machine" width="100%">
</p>

| State | Meaning | Recording |
|---|---|---|
| `disarmed` | Someone is home. Live view only. | Nothing, not even in RAM |
| `arming` | Exit delay running after you pressed *Arm*. | Nothing |
| `armed` | House is empty and guarded. | Pre buffer in RAM only |
| `pending` | Presence confirmed. Entry delay running. | Writing to disk |
| `triggered` | Nobody disarmed in time. Full alarm. | Writing to disk |

The state machine is pure logic with time passed in from outside, which makes it fully deterministic
in tests. The current state is persisted: after a power cut the server comes back **armed**.

### Recorder · `recorder.py`

<p align="center">
  <img src="assets/event-timeline.svg" alt="Life of an intrusion event" width="100%">
</p>

* While armed, the last `prebuffer_s` seconds are kept in RAM.
* On detection a new file is opened and the pre buffer is written first, so the event includes the
  moments before the trigger.
* Frames are stored as JSON lines at `frame_hz`, compressed with **zstd** (Python 3.14 standard library,
  gzip fallback on older versions). A typical event uses about 1 MB per hour.
* The event closes after `idle_stop_s` seconds without movement or after `max_event_s`.
* Every hour, recordings older than `retention_days` are deleted, then the oldest ones until the total is
  below `quota_gb`. The event entry stays in the history, marked as *deleted by retention*.

### Decision layer · `decider.py`

AetherGuard can ask a **System 1 decision model** to judge each event. These models do not generate
text: they read a textual *state* and answer *typed questions* with calibrated probabilities in a
single forward pass, which makes them fast, cheap and impossible to derail with free text.

| Backend | Provider | Where it runs | Status |
|---|---|---|---|
| **Laya** | ConvAI Innovations, Apache 2.0 | On the home server, CPU, weights about 800 MB | Implemented |
| **JEV** | TypeSafe AI, proprietary | Cloud, early access | Interface ready, API not public yet |

When an event starts, the Core writes a description of the scene in English: local time, duration,
zones crossed in order, estimated persons, peak motion, how often the signal flickered, nodes online and
fixed household notes such as *"a cat lives here"*. Then it asks:

| Question | Type | Answers |
|---|---|---|
| `cause` | choice | `intruder`, `pet`, `environment`, `sensor_fault` |
| `threat` | score | from *no threat* to *certain intrusion* |
| `escalate` | yes or no | probability that the owner should be alerted now |

Two modes are available:

* **`annotate`** (default): the label is stored with the event and added to the alert text
  (*"Model: intruder 94 %"*). The alarm still follows the rules.
* **`gate`**: if the model says pet, environment or sensor fault with confidence above
  `gate_confidence`, the pending alarm is cancelled. The recording is kept and a low priority
  notification is sent.

The model is called once per event, never per frame. With Laya, no data leaves the house.

### Notifier · `notify.py`

| Channel | Use |
|---|---|
| **Web Push** | Native notifications on the installed app. VAPID keys are generated on first start. On iPhone it requires iOS 16.4 or later and the app added to the Home Screen. |
| **ntfy** | Optional fallback through the ntfy app, useful while setting up. |

| Notification | Priority |
|---|---|
| Presence detected, alarm in N seconds | normal |
| ALARM: someone is in the house | high |
| Event closed, system still armed | normal |
| Sensors offline while armed | high |
| Event filtered by the decision layer | low |
| Armed, disarmed, repeated wrong PIN | low to high |

### API · `api.py`

REST endpoints for commands and history, a WebSocket for live data, and static hosting of the app
from the same origin. All endpoints except `/api/health` require the Bearer token. The full list is in
[04 Reference](04-reference.md).

### Storage · `storage.py`

SQLite in WAL mode with four tables: `events`, `arm_log`, `push_subs` and `kv` (persisted alarm state).
Recordings live next to it under `data/recordings/<date>/`.

## 3 · AetherGuard app

A Progressive Web App built with React, Vite and TypeScript, served directly by the Core.

| Screen | Content |
|---|---|
| **Home** | Alarm state ring with countdown, arm button, PIN keypad, live zones, motion graph, sensor health |
| **Events** | History with outcome, zones, decision label and size |
| **Event detail** | Facts, decision layer answers, interactive replay timeline |
| **Settings** | Enable notifications, test alert, current configuration, activity log |

Why a PWA instead of a native app: one codebase for iPhone, Android and desktop, no App Store review
and no developer account. If critical alerts that bypass silent mode are needed later, the same
interface can be wrapped with Capacitor into a native app.

## 4 · Deployment

| Item | Choice |
|---|---|
| Hardware | Raspberry Pi 5, 8 GB, NVMe SSD (an SD card wears out with continuous writes) |
| Runtime | Docker Compose with two services: `ruview` and `core` |
| Remote access | Tailscale: no ports opened on the router, HTTPS certificates included |
| Data | Docker volume for SQLite, recordings, VAPID keys and model weights |

## 5 · Security

An alarm that can be disarmed remotely is a target, so:

* Nothing is exposed to the internet. The app is reachable only through the private Tailscale network.
* API access requires a long random token; the WebSocket authenticates with the first message.
* Disarming requires a PIN. Five wrong attempts lock disarming for five minutes and send a high priority alert.
* Every arm, disarm and failed PIN is written to the activity log.
* If the sensing stream stops while armed, an alert is sent, since this may indicate tampering.

## 6 · Future integrations

All future devices join through **MQTT** (Mosquitto in the same Compose stack) and become additional
inputs for the detector:

* Door and window contacts and PIR sensors via Zigbee2MQTT. WiFi motion plus an open door is an almost
  certain intrusion.
* A siren or relay driven by the `triggered` state.
* IP cameras recording clips only during events, using the same recorder, quota and retention.
* Resident recognition (with cameras) to suppress alarms caused by known people.
