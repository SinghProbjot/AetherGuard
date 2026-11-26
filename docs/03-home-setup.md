# 03 · Home setup

This guide takes AetherGuard from the simulator to a real installation.

## Shopping list

| Item | Notes | Indicative cost |
|---|---|---|
| Raspberry Pi 5, 8 GB, official 27 W power supply | A used x86 mini PC also works | about 100 EUR |
| NVMe SSD with M.2 HAT, or a USB SSD | SD cards wear out with continuous writes | about 40 EUR |
| ESP32-S3 DevKitC, three or four | The original ESP32 and the ESP32-C3 are **not** supported | about 9 EUR each |
| USB power supplies for the nodes | Nodes stay powered in fixed positions | |
| Case with active cooling for the Pi | Optional, recommended | about 15 EUR |

The existing router is kept: it acts as the WiFi transmitter.

## Router notes: TIM fiber modem

The ESP32-S3 works only on the **2.4 GHz** band. TIM modems usually publish a single network name for
2.4 GHz and 5 GHz and move devices between bands automatically. For stable sensing:

1. Open the modem page (usually `http://192.168.1.1`) with the credentials printed on the label.
2. **Split the bands** or create a dedicated 2.4 GHz network for the nodes (for example `Casa-IoT`).
   Disable the automatic band steering for that network if the option is available.
3. **Fix the 2.4 GHz channel** (1, 6 or 11) with a 20 MHz width. Automatic channel changes alter the radio
   environment and force a recalibration.
4. **Reserve an IP address** for the Raspberry Pi in the DHCP settings, for example `192.168.1.20`.
   Reserving addresses for the nodes is useful too, so that zones stay stable.

Exact menu names change between TIM modem models; the settings above exist on all recent ones.

## Node placement

* One node per room to monitor, or one every 5 to 6 meters in open spaces.
* Mount nodes at about 1 to 1.5 meters from the floor, away from large metal objects.
* The best sensitivity is where people walk **between** the router and a node.
* Note which node id goes in which room: you will need it for the zone map.

## Installation

### 1 · Raspberry Pi

1. Flash **Raspberry Pi OS Lite 64 bit** and boot from the SSD.
2. Install Docker and the Compose plugin.
3. Install Tailscale and run `sudo tailscale up`. Install Tailscale on the phone with the same account.

### 2 · ESP32-S3 nodes

Use the firmware and provisioning tool from the RuView repository (`firmware/esp32-csi-node/`):

```bash
python -m esptool --chip esp32s3 --port COM9 --baud 460800 write_flash <images from the RuView release>
python firmware/esp32-csi-node/provision.py --port COM9 \
  --ssid "Casa-IoT" --password "<wifi password>" --target-ip 192.168.1.20
```

Repeat for each node and label it.

### 3 · AetherGuard stack

```bash
git clone <this repository> && cd AetherGuard
cp deploy/.env.example deploy/.env
cp server/config.example.toml deploy/config.toml
```

In `deploy/.env` set three random tokens (`openssl rand -hex 32`) and the PIN.
In `deploy/config.toml` set:

```toml
[source]
kind = "ruview"
ruview_ws_url = "ws://ruview:3000/ws/sensing"

[[zones]]
name = "Living room"
nodes = [1, 2]
```

Start everything:

```bash
docker compose -f deploy/docker-compose.yml up -d --build
docker compose -f deploy/docker-compose.yml logs -f core
```

### 4 · App on the phone

1. Expose the app over HTTPS inside the tailnet:
   ```bash
   sudo tailscale serve --bg 8700
   ```
2. On the iPhone open `https://<pi-name>.<tailnet>.ts.net` in Safari.
3. Share, then **Add to Home Screen**. Open AetherGuard from the new icon.
4. Enter the token, then **Settings, Enable notifications, Test**.

## Calibration, first week

| Step | What to do | What to look for |
|---|---|---|
| 1 | Leave the house empty for 30 minutes, disarmed | Zones stay empty, motion stays low. If not, raise `motion_scale` or `min_motion`. |
| 2 | Walk through every room | The right zone lights up. If not, review the node to zone map. |
| 3 | Arm with short delays, then come back in | Pending alert arrives, PIN disarms in time. |
| 4 | Keep it armed while away, Laya in `annotate` mode | Count false alarms and read the model labels in the events. |
| 5 | Unplug a node while armed | A *Sensors offline* alert arrives. |

Only after a stable week consider `mode = "gate"` for the decision layer.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Nodes online 0 of N | Node not on the 2.4 GHz network, wrong target IP, or `RUVIEW_UDP_ALLOW` does not include the node subnet |
| Constant presence in an empty house | Fans, curtains or a moving appliance near a node; raise thresholds or add the zone to `ignore_zones` |
| No push on iPhone | App not opened from the Home Screen icon, iOS older than 16.4, or not on HTTPS |
| The app cannot connect from outside | Tailscale not active on the phone |
