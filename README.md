# Landbook — Home Assistant HACS Integration

A HACS custom integration for Landbook smart home devices, reverse-engineered from the official Landbook app. Devices are controlled directly over your local network whenever reachable, falling back automatically to the Landbook cloud (MQTT over TLS) when they're not — no polling either way.

> [!IMPORTANT]
> **A Landbook account is required, even though control happens locally.** This integration doesn't provision devices onto your Wi-Fi or pair them — that only happens through the official **Landbook** app, which is also where you create the account this integration logs into. If your fan's manual never mentioned the Landbook app, or you haven't created a Landbook account and added your device there first, set that up before trying this integration; it has nothing to connect to otherwise.

## Entities

Which entities appear depends on the device type. Additional entities are created automatically from the device's TSL model: controls for its other writable properties, and a sensor for each read-only numeric property, using the unit the TSL reports.

### Tower Fan (OmniBreeze DC2313R)

| Entity | Type | Description |
|--------|------|-------------|
| Fan | `fan` | Power, speed (percentage), mode (preset), oscillation |
| Device Display | `light` | LED display on/off |
| Device Sound | `switch` | Beep sounds on/off |
| Temperature | `sensor` | Ambient temperature (°F, read-only) |
| Mode | `select` | Operating mode (Normal / Natural / Sleep / Auto) |
| Countdown | `select` | Sleep timer (Cancel / 1 h / 2 h / … / 12 h) |

### Portable Power Station (IEETek SP5000)

| Entity | Type | Description |
|--------|------|-------------|
| Battery Level | `sensor` | Battery percentage |
| Total Input Power | `sensor` | Combined input power (W) |
| Total Output Power | `sensor` | Combined output power (W) |
| AC Input Power | `sensor` | AC input power (W) |
| DC Input Power | `sensor` | DC input power (W) |
| Remaining Charging Time | `sensor` | Time until full charge |
| Remaining Runtime | `sensor` | Estimated time until empty |

### Portable Power Station (ECO-WORTHY PPS2400)

| Entity | Type | Description |
|--------|------|-------------|
| AC on/off, DC on/off, USB on/off | `switch` | Output ports |
| ATS on/off, Super Power on/off | `switch` | Transfer switch and Super Power mode |
| AC charging mode | `select` | N-, Q- or S-Charging |
| LED light, Monitor brightness | `select` | Flashlight level and screen brightness |
| Device standby time, DC standby time, Screen off time | `number` | Timeouts (min) |
| Breathing light on/off | `light` | Status light |
| Battery power, input and output power, remaining times | `sensor` | Telemetry from the TSL |
| Battery Temperature Level | `sensor` | The app's C-to-H gauge position, not degrees |

ECO mode isn't supported yet.

## Tested Devices

| Device | Model |
|--------|-------|
| OmniBreeze Tower Fan with Internal Oscillation and Wi-Fi | DC2313R |
| IEETek Portable Power Station | SP5000 |
| ECO-WORTHY Portable Power Station (rebranded Allwei) | PPS2400 |

Other Landbook devices may work but have not been verified. Unrecognized devices are still set up, with generic entities, and Home Assistant shows a Repairs notice linking to a prefilled report. To get yours supported properly, open a [New device support](https://github.com/zackwag/landbook-ha/issues/new?template=new_device.yml) issue and attach its diagnostics file.

## Installation

### HACS (recommended)

1. In HA, go to **HACS → Integrations**
2. Search for **Landbook** and click **Install**
3. Restart Home Assistant

### Manual

Copy `custom_components/landbook/` into your HA `config/custom_components/` directory, then restart.

## Setup

0. Make sure your device is already set up in the official **Landbook** app first (Wi-Fi provisioning + account creation) — this integration connects to devices already on your account, it doesn't add new ones to your network.
1. Go to **Settings → Devices & Services → Add Integration → Landbook**
2. Select your region (US, EU, or CN)
3. Enter your Landbook account email and password
4. Select the device to add

## Supported Regions

| Region | API |
|--------|-----|
| United States | `iot-api.quectelus.com` |
| Europe | `iot-api.quecteleu.com` |
| China | `iot-gateway.quectel.com` |

EU and CN support is untested — if you try it, please open an issue to report whether it works.

## Options

After setup, click **Configure** on the integration card to change:

| Option | Default | Description |
|--------|---------|-------------|
| Temperature unit | °F | The device always reports temperature in °F. Selecting °C converts the value for display in Home Assistant. |
| Show Wi-Fi signal strength sensor | Off | Adds a signal strength sensor (dBm). **Requires a REST API call every 5 minutes** — this is additional polling on top of the normal push-based connection. Enable only if you need it. |

## Requirements

- [`landbook-api`](https://github.com/zackwag/landbook-api) (installed automatically) — the standalone Python client for the Landbook cloud API (REST auth/device discovery and MQTT pub/sub) that this integration is built on. It pulls in `paho-mqtt >= 2.0.0` and `pycryptodome >= 3.0.0`.
- Home Assistant 2024.1.0 or newer

## Notes

### All devices

- **State on startup** — the integration requests a full state read from the device on every connect and reconnect, so entities reflect actual device state after a restart even if the device was already on.
- **Device availability** — all entities go unavailable if the device drops off the Landbook cloud (MQTT `onl_` event). They recover automatically when the device reconnects.
- **Session expiry** — the access token (2-hour lifetime) is renewed automatically in the background using the account's refresh token, both proactively on a timer and whenever a reconnect or API call needs it. If the refresh token itself has expired or been revoked, Home Assistant will prompt you to re-enter your password from the integration card. No need to remove and re-add the device.
- The integration auto-detects properties from the device's TSL model. If detection is wrong for your device, open a [New device support](https://github.com/zackwag/landbook-ha/issues/new?template=new_device.yml) issue with its diagnostics file.
- One MQTT connection is maintained per account regardless of how many devices you add. All devices on the same account share a single connection — adding a second device does not open a second connection to the broker.

### Tower Fan

- **Fan speed in Auto mode** — speed shows as unknown while Auto is active. The device controls speed autonomously in this mode and does not push immediate updates, matching the behavior of the native Landbook app. Speed resumes showing when you switch back to another mode.
- **Temperature** updates arrive when the device reports a state change — there is no fixed polling interval.
- **Fan controls availability** — speed, mode, oscillation, countdown, sound, and display entities are marked unavailable while the fan is off, matching the behavior of the Landbook app. Temperature and signal strength remain available regardless of fan state.
- **State on power-on** — the device resets speed, mode, and sound to defaults on every power cycle, regardless of what turned it on (HA, the app, or the physical button) or what settings were active before it was turned off. This happens on the Landbook cloud side, not in this integration, so there is no reliable way to restore previous settings after power-on — commands sent immediately after turn-on are overwritten by the reset. A previous "Restore state" option attempted to work around this by re-sending settings after a delay; it was removed because the cloud's reset is not consistently timed, so the workaround could not be made reliable.

## Troubleshooting

### Diagnostics

On the device page in Home Assistant, click the three-dot menu → **Download diagnostics**. The report includes the device's full TSL model (fetched live, read-only properties included), its current values, the last 600 messages it sent (cloud `bus_`/`onl_`/`ack_` and local), detected TSL properties, current state, MQTT and local control connection status, and firmware version. Credentials, the device key, and the local control key are redacted. Attach this when opening an issue.

### Debug logging

Enable debug logging in `configuration.yaml`:

```yaml
logger:
  default: warning
  logs:
    custom_components.landbook: debug
```

## Releasing a New Version

Releases are managed by [release-please](https://github.com/googleapis/release-please). Merging to `main` with Conventional Commit messages automatically opens a release PR that bumps the version, updates the changelog, and — once merged — tags the release. The GitHub Actions workflow publishes a GitHub Release from the tag, and HACS notifies users once it is live.
