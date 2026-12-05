#!/bin/bash
# Runs as root after the complete installation: creates and (re)starts the systemd service.
PDIR=$3
PBIN=$LBPBIN/$PDIR
PLOGS=$LBPLOG/$PDIR
SERVICE=/etc/systemd/system/volvo2mqtt.service

echo "<INFO> volvo2mqtt postroot: installing systemd service"
chmod 755 "$PBIN/volvo2mqtt.py"
mkdir -p "$PLOGS" && chown loxberry:loxberry "$PLOGS"
touch "$PLOGS/volvo2mqtt.log" && chown loxberry:loxberry "$PLOGS/volvo2mqtt.log"

cat > "$SERVICE" <<EOT
[Unit]
Description=Volvo Energy API to MQTT (LoxBerry plugin volvo2mqtt)
After=network-online.target mosquitto.service
Wants=network-online.target

[Service]
Type=simple
User=loxberry
Group=loxberry
Environment=PYTHONUNBUFFERED=1
Environment=LBHOMEDIR=$LBHOMEDIR
ExecStart=/usr/bin/python3 $PBIN/volvo2mqtt.py
StandardOutput=append:$PLOGS/volvo2mqtt.log
StandardError=append:$PLOGS/volvo2mqtt.log
Restart=always
RestartSec=30

[Install]
WantedBy=multi-user.target
EOT
chmod 644 "$SERVICE"
systemctl daemon-reload || { echo "<ERROR> systemctl daemon-reload failed"; exit 2; }
systemctl enable volvo2mqtt.service || echo "<WARNING> could not enable service"
systemctl restart volvo2mqtt.service || echo "<WARNING> could not start service"

# Make the MQTT Gateway pick up the new subscription file
if [ -x "$LBHOMEDIR/sbin/mqtt-handler.pl" ]; then
  "$LBHOMEDIR/sbin/mqtt-handler.pl" action=restartgateway >/dev/null 2>&1 || true
fi
echo "<OK> volvo2mqtt service installed"
exit 0
