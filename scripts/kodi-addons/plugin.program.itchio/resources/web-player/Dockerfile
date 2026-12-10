# The itch.io add-on's web player: Chromium in kiosk mode on cage (a Wayland
# screen for one app), for browser games while Kodi steps aside. Built on the
# Pi by the add-on (Play in browser -> Set it up), or by hand:
#   docker build --pull -t livingroom-web-player .
# Debian 13: its Mesa (25) drives the Pi 5's GPU (V3D 7.1).
FROM debian:trixie-slim
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      chromium cage seatd wlr-randr \
      libgl1-mesa-dri libegl-mesa0 libgbm1 \
      fonts-dejavu-core fonts-noto-color-emoji \
      python3 ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && useradd -m -u 1000 -s /bin/sh player
COPY entrypoint.sh session.sh serve.py /opt/player/
RUN chmod 755 /opt/player/entrypoint.sh /opt/player/session.sh
ENTRYPOINT ["/opt/player/entrypoint.sh"]
