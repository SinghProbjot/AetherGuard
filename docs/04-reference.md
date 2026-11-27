# 04 · Reference

## Configuration

The Core reads a TOML file (`server/config.example.toml` is the template). Secrets can be provided through
environment variables instead: `AG_TOKEN`, `AG_PIN`, `RUVIEW_API_TOKEN`.

### `[server]`

| Key | Default | Description |
|---|---|---|
| `host` | `0.0.0.0` | Listen address |
| `port` | `8700` | HTTP port for API and app |
| `token` | | Bearer token required by the app. The server refuses to start without it. |
| `pin` | | PIN required to disarm |
| `data_dir` | `data` | SQLite database, recordings, VAPID keys |
| `app_dir` | `../app/dist` | Built app served on `/` |
| `timezone` | `Europe/Rome` | Used in the decision layer descriptions |
| `language` | `en` | Language of push and ntfy notifications and of the default zone name: `en` or `it`. The app has its own language setting on each device. |

### `[source]`

| Key | Default | Description |
|---|---|---|
| `kind` | `simulator` | `simulator` or `ruview` |
| `ruview_ws_url` | `ws://localhost:3000/ws/sensing` | RuView sensing stream |
| `ruview_token` | | RuView API token, sent as Bearer |
| `motion_scale` | `1.0` | Divides RuView `motion_band_power` to normalize motion to 0..1 |
| `stale_after_s` | `10` | Seconds without data before sensors are considered offline |

### `[alarm]`

| Key | Default | Description |
|---|---|---|
| `exit_delay_s` | `60` | Time to leave after arming |
| `entry_delay_s` | `30` | Time to disarm after a detection. `0` sends the full alarm immediately. |

### `[detection]`

| Key | Default | Description |
|---|---|---|
| `min_confidence` | `0.6` | Minimum presence confidence |
| `min_motion` | `0.25` | Minimum normalized motion to count as movement |
| `confirm_s` | `4` | Seconds of continuous movement before detection |
| `still_confirm_s` | `20` | Seconds of continuous still presence before detection |
| `max_gap_s` | `1.5` | Longest gap tolerated inside a continuous sequence |
| `ignore_zones` | `[]` | Zones that never trigger the alarm |

### `[recording]`

| Key | Default | Description |
|---|---|---|
| `prebuffer_s` | `30` | Seconds kept in RAM before the detection |
| `frame_hz` | `5` | Frames per second written to disk |
| `idle_stop_s` | `120` | Seconds without movement that close an event |
| `max_event_s` | `1800` | Maximum length of a single event |
| `quota_gb` | `20` | Maximum total size of recordings |
| `retention_days` | `30` | Maximum age of recordings |
| `record_raw` | `false` | Also store the raw RuView message, much larger |

### `[decider]`

| Key | Default | Description |
|---|---|---|
| `backend` | `none` | `none`, `laya` or `jev` |
| `mode` | `annotate` | `annotate` labels events, `gate` may filter them |
| `gate_confidence` | `0.9` | Minimum confidence to filter an event in `gate` mode |
| `laya_model` | `english` | `english`, `multilingual` or `typed-decisions` |
| `context` | | Fixed household notes added to every description |

Laya needs the optional dependency: `pip install -e ".[laya]"`, or `WITH_LAYA=1` when building the image.

### `[notify]`

| Key | Default | Description |
|---|---|---|
| `webpush` | `true` | Enable Web Push |
| `vapid_subject` | `mailto:admin@aetherguard.local` | Contact claim required by push services |
| `ntfy_url` | | For example `https://ntfy.sh` |
| `ntfy_topic` | | Topic to publish on |

### `[[zones]]`

Repeat the block for each zone.

| Key | Description |
|---|---|
| `name` | Zone name shown in the app and in alerts |
| `nodes` | ESP32 node ids that belong to the zone |

## REST API

Base path `/api`. Every endpoint except `/api/health` requires `Authorization: Bearer <token>`.

| Method | Path | Body | Description |
|---|---|---|---|
| `GET` | `/health` | | Liveness and version, no authentication |
| `GET` | `/state` | | Alarm state, deadline, open event, sensors, last frame |
| `GET` | `/config` | | Zones, delays, recording limits, decider, simulator scenarios |
| `POST` | `/arm` | `{ "exit_delay_s": 60 }` optional | Start arming. `409` if not disarmed. |
| `POST` | `/disarm` | `{ "pin": "1234" }` | Disarm. `403` wrong PIN, `429` locked (seconds left in the `Retry-After` header). |
| `GET` | `/events?limit=50&offset=0` | | Event history, newest first |
| `GET` | `/events/{id}` | | One event with decision layer answers |
| `GET` | `/events/{id}/frames?max_points=600` | | Recorded frames, downsampled for replay |
| `DELETE` | `/events/{id}` | | Delete a closed event and its recording |
| `GET` | `/log?limit=100` | | Activity log: arm, disarm, PIN failures, sensors |
| `GET` | `/push/vapid` | | Public VAPID key for subscriptions |
| `POST` | `/push/subscribe` | Push subscription JSON | Register this device for alerts |
| `POST` | `/push/test` | | Send a test notification |
| `POST` | `/dev/scenario` | `{ "scenario": "intruder" }` | Simulator only |

### Event object

| Field | Description |
|---|---|
| `id`, `started_at`, `detected_at`, `ended_at` | Identifier and epoch timestamps |
| `status` | `open` or `closed` |
| `outcome` | `triggered`, `disarmed_in_delay`, `disarmed`, `filtered`, `cleared`, `restart`, `shutdown` |
| `kind` | `moving` or `still` |
| `zones`, `max_persons`, `max_motion`, `confidence` | What was detected |
| `decision` | `backend`, `label`, `label_confidence`, `threat`, `escalate`, `latency_ms`, `state_text` |
| `recording_path`, `recording_bytes`, `frames` | Recording, `null` once deleted by retention |

## Live WebSocket

Connect to `/ws/live`, then send `{"token": "<token>"}` as the first message within five seconds.
The server then pushes:

| `type` | `data` | When |
|---|---|---|
| `state` | Same object as `GET /api/state` | On connect and on every state change |
| `frame` | Normalized sensing frame | Twice per second |
| `event` | `id`, `zones`, `kind` | An event starts |
| `decision` | Decision layer answers with `event_id` | The model has answered |
| `event_closed` | `id`, `outcome` | An event ends |

## Recording format

One file per event under `data/recordings/<YYYY-MM-DD>/event-<id>.jsonl.zst`. Each line is a frame:

```json
{"ts": 1800000000.2, "source": "esp32", "presence": true, "motion_level": "present_moving",
 "motion": 0.71, "confidence": 0.88, "persons": 1,
 "zones": [{"zone": "Living room", "presence": true, "motion": 0.71, "confidence": 0.88, "node_ids": [1, 2]}],
 "nodes_online": [1, 2, 3]}
```

Read it with `zstd -dc file.jsonl.zst` or with `aetherguard.recorder.read_frames`.
