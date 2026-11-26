<p align="center">
  <img src="docs/assets/banner.svg" alt="AetherGuard: home security that senses motion through WiFi, not cameras" width="100%">
</p>

<p align="center">
  <img alt="Status" src="https://img.shields.io/badge/status-alpha-f5b942?style=flat-square">
  <img alt="Tests" src="https://img.shields.io/badge/tests-17%20passing-3ddc97?style=flat-square">
  <img alt="Python" src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-backend-009688?style=flat-square&logo=fastapi&logoColor=white">
  <img alt="React" src="https://img.shields.io/badge/React-18-20232a?style=flat-square&logo=react&logoColor=61DAFB">
  <img alt="PWA" src="https://img.shields.io/badge/PWA-iOS%20%7C%20Android%20%7C%20desktop-5A0FC8?style=flat-square&logo=pwa&logoColor=white">
  <br>
  <img alt="Sensing" src="https://img.shields.io/badge/sensing-RuView%20WiFi%20CSI-4fd1c5?style=flat-square">
  <img alt="Decisions" src="https://img.shields.io/badge/decisions-Laya%20%7C%20JEV-0f2c2f?style=flat-square">
  <img alt="Hardware" src="https://img.shields.io/badge/hardware-Raspberry%20Pi%205%20%2B%20ESP32--S3-A22846?style=flat-square&logo=raspberrypi&logoColor=white">
  <img alt="Docker" src="https://img.shields.io/badge/deploy-Docker%20Compose-2496ED?style=flat-square&logo=docker&logoColor=white">
</p>

<p align="center">
  <a href="#what-it-is">What it is</a> &nbsp;·&nbsp;
  <a href="#how-it-works">How it works</a> &nbsp;·&nbsp;
  <a href="#architecture">Architecture</a> &nbsp;·&nbsp;
  <a href="#getting-started">Getting started</a> &nbsp;·&nbsp;
  <a href="#documentation">Documentation</a>
</p>

## What it is

**AetherGuard is a self hosted home alarm that detects people moving inside the house by reading
how they disturb the WiFi signal.** There are no cameras and no microphones: small WiFi modules placed in
the rooms listen to the signal of the home router, and a small server at home turns those measurements
into presence and motion.

You use it from a phone app:

* **At home, disarmed.** You can look at the house live: which rooms have movement, how many people,
  how intense the motion is. Nothing is recorded.
* **Away, armed.** As soon as someone moves inside, you get a notification on the phone, the event
  is recorded on the home server and you can replay it later.

Everything runs inside the house. No subscription and no cloud account are needed for sensing,
alarms or recordings.

## How it works

1. **Sensing.** The fiber router fills the house with WiFi. ESP32-S3 modules (about 9 EUR each) measure
   the fine structure of that signal, called *Channel State Information*, and stream it to the server.
2. **Understanding.** [RuView](https://github.com/ruvnet/RuView), an open source WiFi sensing engine,
   turns the raw signal into presence, motion intensity and an estimated person count.
3. **Deciding.** AetherGuard Core checks that the movement is real and continuous, runs the alarm
   state machine and, when something happens, asks a **System 1 decision model**
   ([Laya](https://huggingface.co/convaiinnovations/laya), running locally) whether it looks like an
   intruder, a pet, environmental noise or a sensor fault.
4. **Acting.** The phone receives a push notification. The event is saved with the 30 seconds that
   preceded it, compressed, and old recordings are deleted automatically.

<p align="center">
  <img src="docs/assets/state-machine.svg" alt="Alarm state machine" width="100%">
</p>

When you come back home the alarm gives you an entry delay to disarm with your PIN before the full
alarm goes off. If you prefer a single immediate alert, set the entry delay to zero.

## Architecture

<p align="center">
  <img src="docs/assets/architecture.svg" alt="AetherGuard system architecture" width="100%">
</p>

| Layer | Component | Technology |
|---|---|---|
| Radio | Home router as transmitter, ESP32-S3 nodes as receivers | WiFi 2.4 GHz, CSI |
| Signal processing | RuView sensing server | Rust, Docker, WebSocket |
| Alarm logic | AetherGuard Core: adapter, detector, state machine, recorder | Python 3.12+, FastAPI, SQLite |
| Decisions | Decision layer with typed questions | Laya (local), JEV (optional cloud) |
| Delivery | Notifier and API | Web Push (VAPID), ntfy, REST, WebSocket |
| Client | AetherGuard app | React, Vite, TypeScript, installable PWA |
| Remote access | Private tunnel to the home server | Tailscale, HTTPS |

Read the full design in **[docs/01-architecture.md](docs/01-architecture.md)**.

<p align="center">
  <img src="docs/assets/event-timeline.svg" alt="Life of an intrusion event" width="100%">
</p>

## Features

| | |
|---|---|
| **Camera free sensing** | Presence, motion and person count from WiFi signals, through walls. |
| **Smart confirmation** | Movement must be continuous for a few seconds; flicker and isolated spikes are ignored. |
| **Entry and exit delays** | Time to leave after arming, time to disarm when you come back. |
| **Event recording** | Only while armed, with a 30 second pre buffer, compressed with zstd. |
| **Storage that never fills up** | Disk quota in GB and retention in days, cleaned automatically. |
| **Decision layer** | Each event is labelled intruder, pet, environment or sensor fault, with calibrated confidence. |
| **Tamper awareness** | Alert if the sensors go silent while armed; stays armed after a power cut. |
| **PIN protection** | Disarming needs a PIN; five wrong attempts lock disarming for five minutes. |
| **Live app** | Zones, people, motion graph, event history and replay, on any phone or desktop. |
| **Simulator** | Realistic scenarios (intruder, pet, noise, owner returning, sensors offline) without hardware. |

## Getting started

### Try it now, no hardware needed

```bash
# server
cd server
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"          # on Linux or Raspberry Pi: .venv/bin/pip
cp config.example.toml config.toml              # set token and pin
.venv/Scripts/python -m pytest                  # run the test suite
.venv/Scripts/python -m aetherguard -c config.toml

# app, in a second terminal
cd app
npm install
npm run build                                   # served by the server at http://localhost:8700
```

Open `http://localhost:8700`, enter the token, and use the **Simulator** card to play an intruder,
a pet or a returning owner.

### Run it at home

You need a Raspberry Pi 5 with an SSD and two to four ESP32-S3 modules. Your existing router stays as it
is. The complete shopping list, wiring and calibration procedure are in
**[docs/03-home-setup.md](docs/03-home-setup.md)**.

```bash
cp deploy/.env.example deploy/.env
cp server/config.example.toml deploy/config.toml
docker compose -f deploy/docker-compose.yml up -d --build
```

## Project structure

```
AetherGuard/
├── server/                 AetherGuard Core (Python)
│   ├── aetherguard/
│   │   ├── sources/        RuView adapter and simulator
│   │   ├── detector.py     intrusion confirmation window
│   │   ├── alarm.py        alarm state machine
│   │   ├── recorder.py     pre buffer, compressed recordings, quota, retention
│   │   ├── decider.py      Laya and JEV decision layer
│   │   ├── notify.py       Web Push and ntfy
│   │   ├── engine.py       orchestration
│   │   └── api.py          REST, WebSocket, app hosting
│   └── tests/
├── app/                    Progressive Web App (React, Vite, TypeScript)
├── deploy/                 Dockerfile and Docker Compose for the home server
└── docs/                   documentation and diagrams
```

## Documentation

| Document | Content |
|---|---|
| [01 Architecture](docs/01-architecture.md) | Components, data flow, state machine, recording, decision layer, security |
| [02 Roadmap](docs/02-roadmap.md) | What is done and what comes next |
| [03 Home setup](docs/03-home-setup.md) | Hardware, router notes, installation, calibration |
| [04 Reference](docs/04-reference.md) | Configuration options, REST API, WebSocket messages |

## Project status

The server and the app are complete and verified end to end with the simulator.
The next step is the installation at home with real ESP32-S3 nodes and the calibration of the
thresholds on real data.

## Acknowledgements

* [RuView](https://github.com/ruvnet/RuView) for the WiFi sensing engine (MIT).
* [Laya](https://github.com/LeonaDavinci/laya-system-one) by ConvAI Innovations for the open System 1
  decision model (Apache 2.0).
* [JEV](https://en.wikipedia.org/wiki/Jev_(AI_model)) by TypeSafe AI, supported as an optional backend.
