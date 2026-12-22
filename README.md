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

## In Loxone

The plugin registers the subscription `volvo/#` in the LoxBerry MQTT Gateway; the Gateway passes the values to the Miniserver.

- **Input type and name.** Use a *Virtual Input* (not a *Virtual UDP Input*, unless you switched the Gateway to UDP). The name is the topic with underscores instead of slashes, e.g. `volvo/battery_level_pct` → `volvo_battery_level_pct` – exactly as shown in the Gateway's *Incoming overview*.
- **Text values need a Virtual Text Input**: `charging_status`, `charger_connection`, `charging_type`, `charger_power_status`, `last_updated`, `location_updated`, `status/error`, `status/location_error`. All other topics are numbers; a plain Virtual Input shows 0 for a text value.
- **Flags are 0/1 numbers** (`charging`, `charging_ac`, `plugged_in`, `at_home`, `charging_at_home`, `plugged_in_at_home`, `status/ok`) – use a plain Virtual Input (it can be set as a digital input), not a text input. While the car is not charging, `charging` stays 0 and is never re-sent, but the input shows 0 anyway, which is correct. To test, plug the cable in or press *Resend*.
- **`at_home`, `charging_at_home`, `plugged_in_at_home` and `distance_home_m` need the Location API**: add the Location API with scope `location:read` to your app on developer.volvocars.com, sign in again on the plugin page (a new scope needs a new consent) and set the home position (*Use the car's current position as home*). Without the Location API these topics are not published at all; without a home position `at_home` is empty. Check the published values on the plugin page and `status/location_error`.
- **The Gateway sends only changed values.** A parked car keeps the same battery level and range for hours, so after you save a new input to the Miniserver (which restarts it) nothing arrives until a value changes. Press *Resend* in the *Incoming overview* (newer LoxBerry versions) or restart the MQTT Gateway. For a value that must always arrive, enable *Noncached* for it – then every poll (default every 2 minutes) is sent.
- **Resend automatically after every Miniserver restart (LoxBerry 4):** the MQTT Gateway accepts the command `resend` on UDP port 11884 (setting *UDP in port*) and then sends all cached values again. A Virtual Output (UDP to the LoxBerry, port 11884) with the command `resend`, triggered once when the Miniserver starts, does this for you.
- **Quick test of the Loxone side:** open `http(s)://<miniserver>/dev/sps/io/volvo_battery_level_pct/42` in a browser. If the input shows 42, Loxone is set up correctly. If not, check the input's name and type. If the Loxone side works but values still do not arrive, look in the **MQTT Gateway** log (not the plugin log) – e.g. an HTTP error when the Miniserver user configured in LoxBerry lacks rights.

## Support

If the plugin saves you time, you can support its development with a coffee: [buymeacoffee.com/lubosstrejcek](https://buymeacoffee.com/lubosstrejcek).

## License

MIT – see [LICENSE](LICENSE). Published by STREYDA s.r.o. – [terms of use and privacy](https://lubosstrejcek.github.io/LoxBerry-Plugin-Volvo2MQTT/terms.html).
