# Volvo2MQTT – LoxBerry plugin (in development)

Reads the energy state of your own Volvo (charging connection, charging status, charging power, battery level) through the official [Volvo Cars Energy API](https://developer.volvocars.com/apis/energy/v2/overview) and publishes it to MQTT for the Loxone Miniserver. Read-only: no location, no commands.

Typical use: tell which car is charging at a Loxone Wallbox (together with [TeslaFi2MQTT](https://github.com/lubosstrejcek/LoxBerry-Plugin-TeslaFi2MQTT) for a Tesla).

Each user registers their own application on the Volvo Cars Developer Portal (VCC API key + client ID/secret, scopes `openid` and Energy API). The sign-in result page used as OAuth redirect is published here: https://lubosstrejcek.github.io/LoxBerry-Plugin-Volvo2MQTT/callback.html

Published by STREYDA s.r.o. – [terms of use and privacy](https://lubosstrejcek.github.io/LoxBerry-Plugin-Volvo2MQTT/terms.html). License: MIT.
