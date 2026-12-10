#!/bin/sh
# Runs as root in the container (see webplay.py for how it's started):
# seatd hands the screen and input to cage; the browser runs as "player".
set -eu

# The Pi's device groups, by number, so "player" can use the GPU, the sound
# and the controllers (Chromium reads gamepads from /dev/input itself).
for dev in /dev/dri/* /dev/snd/* /dev/input/event*; do
  [ -c "$dev" ] || continue
  gid=$(stat -c %g "$dev")
  [ "$gid" = 0 ] && continue
  name=$(getent group "$gid" | cut -d: -f1)
  if [ -z "$name" ]; then name="pi$gid"; groupadd -g "$gid" "$name"; fi
  usermod -aG "$name" player
done

# Sound to the TV: the HDMI port the TV is on (ALSA_CARD, e.g. vc4hdmi0).
cat > /etc/asound.conf <<CONF
pcm.!default { type plug slave.pcm "hdmi:CARD=${ALSA_CARD:-vc4hdmi0},DEV=0" }
ctl.!default { type hw card ${ALSA_CARD:-vc4hdmi0} }
CONF

mkdir -p /run/player /data
chown player:player /run/player /data
chmod 700 /run/player

# The page that frames the game, and downloaded games, on 127.0.0.1:8763.
runuser -u player -- python3 /opt/player/serve.py &

# seatd without a VT (LibreELEC has no console login to switch to).
SEATD_VTBOUND=0 seatd -u player -g player -l error &
for _ in $(seq 50); do [ -S /run/seatd.sock ] && break; sleep 0.1; done

# Chromium's sandbox needs user namespaces; without them it runs unsandboxed
# (as "player", inside the container).
SANDBOX=""
runuser -u player -- unshare -Ur true 2>/dev/null || SANDBOX="--no-sandbox"

exec runuser -u player -- env \
  HOME=/home/player XDG_RUNTIME_DIR=/run/player LIBSEAT_BACKEND=seatd \
  WLR_DRM_DEVICES="${DRM_CARD:-}" WLR_LIBINPUT_NO_DEVICES=1 \
  SANDBOX="$SANDBOX" GAME_TITLE="${GAME_TITLE:-}" \
  cage -d -- /opt/player/session.sh
