#!/bin/sh
# WLAN-Wache: Antwortet der Router zweimal hintereinander nicht, wird die WLAN-Verbindung neu
# aufgebaut. Am 5.12. hielt sich der Pi fast zehn Minuten fuer verbunden, ohne dass Daten
# durchkamen, bis der Router ihn wegen Inaktivitaet abmeldete.
# Laeuft alle 30 s ueber wlan-wache.timer; merkt sich einen Fehlschlag in /run/wlan-wache.
STATE=/run/wlan-wache
GATEWAY=$(ip -4 route show default dev wlan0 2>/dev/null | awk '{print $3; exit}')
[ -z "$GATEWAY" ] && exit 0            # kein WLAN-Weg (etwa am Kabel): nichts zu tun
if ping -c 2 -W 2 -I wlan0 "$GATEWAY" >/dev/null 2>&1; then
    rm -f "$STATE"
    exit 0
fi
if [ -f "$STATE" ]; then
    logger -t wlan-wache "Router $GATEWAY antwortet nicht, WLAN wird neu verbunden"
    rm -f "$STATE"
    nmcli device disconnect wlan0 >/dev/null 2>&1
    sleep 2
    nmcli device connect wlan0 >/dev/null 2>&1 || nmcli connection up wlan-heim >/dev/null 2>&1
else
    touch "$STATE"
fi
