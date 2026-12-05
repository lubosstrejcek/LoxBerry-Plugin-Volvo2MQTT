# Volvo2MQTT – LoxBerry plugin

Reads the charging and battery state of your own Volvo through the official [Volvo Cars Energy API v2](https://developer.volvocars.com/apis/energy/v2/overview) and publishes it to MQTT, so the LoxBerry MQTT Gateway can pass it to the Loxone Miniserver.

- **Read-only.** Energy API scopes `energy:state:read`, `energy:capability:read` and (optional) Location API `location:read` – no commands. The API serves cloud data, the car is never woken up.
- **No Bluetooth, no third-party cloud.** Your LoxBerry talks to Volvo directly with your own developer app; tokens stay on the LoxBerry.
- Pure Python standard library (no pip packages), runs as a systemd service as user `loxberry`.
- Config changes from the web page apply within seconds, no restart needed. The Volvo ID sign-in is renewed automatically while the plugin runs.

## Typical use

Tell which car is charging on a Loxone Wallbox: `volvo/charging_ac = 1` while your Volvo is charging on AC. Together with [TeslaFi2MQTT](https://github.com/lubosstrejcek/LoxBerry-Plugin-TeslaFi2MQTT) for a Tesla you can feed a user ID into the Wallbox block (input `Uid`) and log every charging session per car.

## MQTT topics (retained, base topic `volvo`)

| Topic | Value |
|---|---|
| `volvo/charging` | 1 = charging (`charging_status` = CHARGING) |
| `volvo/charging_ac` | 1 = charging on AC (home/wallbox) |
| `volvo/plugged_in` | 1 = cable connected |
| `volvo/charging_status` | CHARGING, IDLE, SCHEDULED, DONE, DISCHARGING, ERROR |
| `volvo/charger_connection` | CONNECTED, DISCONNECTED, FAULT |
| `volvo/charging_type` | AC / DC |
| `volvo/charger_power_status`, `charging_power_kw` | power state and charging power (if the car reports it) |
| `volvo/battery_level_pct`, `range_km`, `target_level_pct`, `time_to_target_min` | battery |
| `volvo/last_updated`, `last_updated_epoch` | newest timestamp reported by the car |
| `volvo/at_home`, `charging_at_home`, `plugged_in_at_home`, `distance_home_m` | 1 = parked within *home radius*; charging there (Location API, needs home position) |
| `volvo/latitude`, `longitude`, `location_updated` | latest known parked position |
| `volvo/status/ok`, `status/error`, `status/lastpoll`, `status/signin_days_left`, `status/location_error` | plugin health |
| `volvo/status/alert` | 1 = Volvo could not be read for 30 minutes in a row, 2 = sign-in expires within 14 days (for a notification in Loxone) |

## Setup

1. On [developer.volvocars.com](https://developer.volvocars.com) create an application ("Publish" it for your own Volvo ID). You get a **VCC API key**, a **client ID** and a **client secret**. Select the Energy API scopes `energy:state:read` and `energy:capability:read` (and Location API `location:read` for *at home*) and register the redirect URI `https://lubosstrejcek.github.io/LoxBerry-Plugin-Volvo2MQTT/callback.html` (or your own page that shows the full callback address).
2. Install the plugin ZIP in LoxBerry (System → Plugin Management).
3. On the plugin page fill in VCC API key, client ID, client secret and the VIN of your car, save.
4. *Start sign-in* → open the Volvo ID sign-in, log in and allow access → copy the address shown on the result page → paste it into the plugin page → *Finish sign-in*.
5. Park the car at home and press *Use the car's current position as home* (or type latitude/longitude). Status and published values are shown on the same page.

If the plugin does not run for 90 days, the sign-in expires (`status/signin_days_left`) – sign in again.

## Support

If the plugin saves you time, you can support its development with a coffee: [buymeacoffee.com/streyda](https://www.buymeacoffee.com/streyda).

## License

MIT – see [LICENSE](LICENSE). Published by STREYDA s.r.o. – [terms of use and privacy](https://lubosstrejcek.github.io/LoxBerry-Plugin-Volvo2MQTT/terms.html).
