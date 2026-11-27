# 02 · Roadmap

| Phase | Scope | Status |
|---|---|---|
| 0 | Concept, name, architecture | Done |
| 1 | AetherGuard Core without hardware | Done |
| 2 | Progressive Web App | Done |
| 3 | Real hardware at home | Next |
| 4 | IoT devices and physical outputs | Planned |
| 5 | Intelligence on home data | Planned |

## Phase 1 · Core without hardware

- [x] RuView WebSocket adapter with Bearer authentication, tolerant to missing fields
- [x] Simulator producing RuView messages: intruder, pet, noise, owner returning, sensors offline
- [x] Intrusion detector with confirmation window, ignored zones and still presence
- [x] Alarm state machine with exit and entry delays, restored after restart
- [x] Recorder with RAM pre buffer, zstd compression, disk quota and retention
- [x] Decision layer with Laya (local) and a JEV interface, `annotate` and `gate` modes
- [x] REST API, live WebSocket, PIN with lockout, SQLite storage
- [x] Web Push with auto generated VAPID keys, ntfy fallback
- [x] Test suite (22 tests) and end to end run with the server live
- [x] Dockerfile and Docker Compose stack (RuView and Core)

## Phase 2 · Progressive Web App

- [x] Arm and disarm with PIN keypad, countdown, recording indicator
- [x] Live zones, person count, motion and presence graph
- [x] Event list, event detail with decision layer answers, replay timeline
- [x] Settings: enable notifications, test alert, activity log
- [x] Interface in English and Italian, language chosen per device; notification language set by `server.language`
- [ ] Real push test on iPhone (needs HTTPS through Tailscale, Phase 3)

## Phase 3 · Real hardware at home

- [ ] Buy a Raspberry Pi 5 (8 GB) with NVMe SSD and three or four ESP32-S3 modules
- [ ] Prepare the TIM router: dedicated 2.4 GHz network, fixed channel, address reservation for the Pi
- [ ] Flash and provision the nodes, map nodes to zones in the configuration
- [ ] Verify the real RuView message format, especially per node data, and adjust the adapter
- [ ] Calibrate `motion_scale`, `min_motion`, `min_confidence` and `confirm_s`
- [ ] Tailscale with HTTPS, install the app on iPhone, verify push alerts
- [ ] Enable Laya in `annotate` mode for one or two weeks, then evaluate `gate` mode

## Phase 4 · IoT devices and physical outputs

- [ ] Mosquitto and Zigbee2MQTT: door and window contacts, PIR sensors, fusion in the detector
- [ ] Siren or relay driven by the `triggered` state
- [ ] IP cameras with clips recorded only during events

## Phase 5 · Intelligence on home data

- [ ] RuView adaptive training on the data collected at home
- [ ] JEV backend once its API is available, compared against Laya
- [ ] Resident recognition with cameras to suppress alarms caused by known people
