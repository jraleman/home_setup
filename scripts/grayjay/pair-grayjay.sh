#!/usr/bin/env bash
# Pair the TV's Grayjay add-on with the Grayjay app (phone or computer) and
# copy the app's subscriptions to the TV. Run it from your computer:
#
#   scripts/grayjay/pair-grayjay.sh [pi-address]      (default: 192.168.1.3)
#
# It turns on the add-on's sync, shows a pairing QR code on the TV (and in this
# terminal), waits for the app to connect, then rebuilds the YouTube channels in
# Live TV if the YouTube guide is installed. Needs SSH key access to the Pi and
# `qrencode` on this computer for the QR code (otherwise it prints the link).
set -euo pipefail

PI="${1:-192.168.1.3}"
WAIT_SECS="${WAIT_SECS:-600}"
D=/storage/.kodi/userdata/addon_data/plugin.video.grayjay
PNG=/storage/.kodi/userdata/grayjay-pair.png

die() { echo "error: $*" >&2; exit 1; }
pi() { ssh -o ConnectTimeout=5 -o BatchMode=yes "root@$PI" "$@"; }

pi true 2>/dev/null || die "can't SSH to root@$PI without a password (see 02 · Step 4)"
pi "test -d /storage/.kodi/addons/plugin.video.grayjay" ||
  die "the Grayjay add-on isn't installed (see 03 · C4)"

# Number of entries in a JSON file on the Pi (0 if missing).
count() { pi "python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))))' $1 2>/dev/null || echo 0"; }

# Kodi JSON-RPC helper on the Pi: keep the connection open long enough to reply.
RPC='rpc() { (printf "%s" "$1"; sleep 2) | nc 127.0.0.1 9090; }'

echo "1/4  Turning on sync in the Grayjay add-on..."
pi "$RPC; D=$D"'
  set -e
  if ! grep -q "<setting id=\"sync_enabled\">true<" "$D/settings.xml" 2>/dev/null; then
    # Change the setting through Kodi so it sticks (Kodi rewrites settings.xml).
    printf "%s\n" "import xbmcaddon" \
      "xbmcaddon.Addon(\"plugin.video.grayjay\").setSetting(\"sync_enabled\", \"true\")" \
      > /storage/.kodi/userdata/gj-enable-sync.py
    kodi-send --action="RunScript(special://profile/gj-enable-sync.py)" >/dev/null
    sleep 3
    rm -f /storage/.kodi/userdata/gj-enable-sync.py
  fi
  PORT=$(sed -n "s/.*id=\"sync_port\"[^>]*>\([0-9]*\)<.*/\1/p" "$D/settings.xml")
  PORT=${PORT:-12315}
  if ! netstat -ltn | grep -q ":$PORT "; then
    # The sync listener only starts with the add-on service: restart it.
    for on in false true; do
      rpc "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"Addons.SetAddonEnabled\",\"params\":{\"addonid\":\"plugin.video.grayjay\",\"enabled\":$on}}" >/dev/null
    done
    i=0
    until netstat -ltn | grep -q ":$PORT "; do
      i=$((i + 1)); [ $i -gt 20 ] && { echo "sync listener did not start; check kodi.log" >&2; exit 1; }
      sleep 1
    done
  fi
  echo "     Sync is listening on port $PORT."
'

echo "2/4  Getting the pairing link..."
URL=$(pi '
  LOG=/storage/.kodi/temp/kodi.log
  N=$(wc -l < $LOG)
  kodi-send --action="RunPlugin(plugin://plugin.video.grayjay/?action=sync_show_pairing_url)" >/dev/null
  i=0
  while [ $i -lt 15 ]; do
    L=$(tail -n +$N $LOG | grep -o "sync pairing URL: grayjay://sync/[A-Za-z0-9_-]*" | tail -1)
    [ -n "$L" ] && break
    i=$((i + 1)); sleep 1
  done
  kodi-send --action="Dialog.Close(all,true)" >/dev/null
  echo "${L#sync pairing URL: }"
')
[ -n "$URL" ] || die "the add-on didn't produce a pairing link; check /storage/.kodi/temp/kodi.log"

before=$(count $D/sync/authorized_devices.json)
subs_before=$(count $D/subscriptions.json)

cleanup() {
  pi "if (printf '%s' '{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"GUI.GetProperties\",\"params\":{\"properties\":[\"currentwindow\"]}}'; sleep 1) | nc 127.0.0.1 9090 | grep -q '\"id\":12007'; then kodi-send --action='Action(Back)' >/dev/null; fi; rm -f $PNG" 2>/dev/null || true
}
trap cleanup EXIT

echo "3/4  Scan the QR code with the Grayjay app:"
echo "     Grayjay -> Settings -> Sync: turn sync on, then add/link a device"
echo "     and scan the code (on the TV, or below). Grayjay Desktop: paste the link."
if command -v qrencode >/dev/null; then
  tmp=$(mktemp --suffix=.png)
  qrencode -s 12 -m 3 -o "$tmp" "$URL"
  scp -q "$tmp" "root@$PI:$PNG"
  rm -f "$tmp"
  pi "kodi-send --action='ShowPicture($PNG)' >/dev/null"
  echo
  qrencode -t ansiutf8 -m 2 "$URL"
else
  echo "     (install qrencode to get a QR code; for now copy this link into the app)"
fi
echo "     Link: $URL"
# Grayjay Desktop can't scan a QR code: it takes the link pasted instead.
if command -v wl-copy >/dev/null && [ -n "${WAYLAND_DISPLAY:-}" ]; then
  printf '%s' "$URL" | wl-copy && echo "     (copied to the clipboard: paste it into Grayjay Desktop)"
elif command -v xclip >/dev/null && [ -n "${DISPLAY:-}" ]; then
  printf '%s' "$URL" | xclip -selection clipboard && echo "     (copied to the clipboard: paste it into Grayjay Desktop)"
fi
echo
echo "     Waiting for the app to connect (up to $(((WAIT_SECS + 59) / 60)) min, Ctrl-C to stop)..."

paired=0
for ((t = 0; t < WAIT_SECS; t += 3)); do
  now=$(count $D/sync/authorized_devices.json)
  if [ "$now" -gt "$before" ]; then paired=1; break; fi
  sleep 3
done
[ $paired = 1 ] || die "no device paired. Check the phone is on the same network as the TV."

echo "4/4  Paired. Syncing subscriptions..."
sleep 20
subs_after=$(count $D/subscriptions.json)
pi 'grep "\[plugin.video.grayjay\].*\(pulled\|pushed\|merged\|sync\)" /storage/.kodi/temp/kodi.log | tail -5 | sed "s/.*\[plugin.video.grayjay\] /     /"' || true
echo "     Subscriptions on the TV: $subs_before before, $subs_after now."
if [ "$subs_after" -eq "$subs_before" ]; then
  echo "     Nothing new arrived. If the app has subscriptions, run 'Sync now' from"
  echo "     YouTube (Grayjay) -> [ Sync ] on the TV, or subscribe from a channel's page."
fi

if pi "test -f /storage/.config/system.d/youtube-guide.service"; then
  echo "     Rebuilding the YouTube channels in Live TV..."
  pi "systemctl start youtube-guide.service; journalctl -u youtube-guide.service -n 1 -o cat" |
    sed 's/^/     /'
  echo "     They appear in Live TV within the hour (or after Power -> Reboot)."
fi
