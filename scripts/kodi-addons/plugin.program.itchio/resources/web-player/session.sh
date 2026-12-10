#!/bin/sh
# Inside cage: the TV at 1920x1080 (the Pi 5 at 4K is too slow for most
# games), then Chromium full screen on the game's page.
out=$(wlr-randr 2>/dev/null | awk 'NR==1 {print $1}')
[ -n "$out" ] && wlr-randr --output "$out" --mode 1920x1080 2>/dev/null || true

exec chromium $SANDBOX \
  --ozone-platform=wayland --kiosk --start-fullscreen \
  --user-data-dir=/data/chromium --password-store=basic \
  --no-first-run --no-default-browser-check --noerrdialogs --disable-infobars \
  --disable-session-crashed-bubble --hide-crash-restore-bubble \
  --disable-features=Translate,MediaRouter,HardwareMediaKeyHandling \
  --check-for-update-interval=31536000 \
  --autoplay-policy=no-user-gesture-required \
  --ignore-gpu-blocklist --enable-gpu-rasterization \
  "http://127.0.0.1:8763/play"
