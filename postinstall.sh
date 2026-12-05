#!/bin/bash
# Runs as user "loxberry" after the plugin files were unpacked.
# Exit codes: 0 = ok, 1 = warning, 2 = fatal
PTEMPDIR=$1
PDIR=$3
PVERSION=$4

PCONFIG=$LBPCONFIG/$PDIR
PDATA=$LBPDATA/$PDIR
PLOGS=$LBPLOG/$PDIR

echo "<INFO> volvo2mqtt postinstall, version $PVERSION"
mkdir -p "$PCONFIG" "$PDATA" "$PLOGS" || { echo "<ERROR> cannot create plugin folders"; exit 2; }

# Restore config and Volvo ID sign-in saved by preupgrade.sh
if [ -d "/tmp/${PTEMPDIR}_upgrade/config" ]; then
  cp -a "/tmp/${PTEMPDIR}_upgrade/config/." "$PCONFIG/" && echo "<OK> config restored after upgrade"
  rm -rf "/tmp/${PTEMPDIR}_upgrade"
fi

CFG="$PCONFIG/volvo2mqtt.json"
if [ ! -f "$CFG" ]; then
  cat > "$CFG" <<'EOF'
{
 "enabled": true,
 "vcc_api_key": "",
 "client_id": "",
 "client_secret": "",
 "redirect_uri": "https://lubosstrejcek.github.io/LoxBerry-Plugin-Volvo2MQTT/callback.html",
 "vin": "",
 "use_location": true,
 "home_lat": "",
 "home_lon": "",
 "home_radius_m": 200,
 "interval": 120,
 "topic": "volvo",
 "mqtt_host": "",
 "mqtt_port": 0,
 "mqtt_user": "",
 "mqtt_pass": "",
 "loglevel": 6
}
EOF
  echo "<OK> default config created"
fi
chmod 600 "$CFG"
[ -f "$PCONFIG/tokens.json" ] && chmod 600 "$PCONFIG/tokens.json"

# Tell the LoxBerry MQTT Gateway to relay our topics to the Miniserver
SUB="$PCONFIG/mqtt_subscriptions.cfg"
if [ ! -f "$SUB" ]; then
  echo "volvo/#" > "$SUB"
  echo "<OK> MQTT Gateway subscription volvo/# created"
fi

touch "$PLOGS/volvo2mqtt.log" && chmod 664 "$PLOGS/volvo2mqtt.log"
exit 0
