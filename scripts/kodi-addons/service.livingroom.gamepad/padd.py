#!/usr/bin/env python3
"""The phone pads, outside Kodi: the livingroom-pad service.

Kodi stops while a browser game plays (the itch.io add-on), and a uinput pad
lives only as long as the program that made it. So the pads run here, in a
systemd service of their own that service.py (the Kodi add-on) installs and
keeps up to date. It also serves the pad page on the same port, so phones
can join while Kodi (and its web server on 8080) is stopped:

    http://<TV>:9095/

    python3 -I padd.py [--port 9095] [--page DIR]
"""
import argparse
import os
import signal
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I leaves the script's folder out

from hub import PORT, Hub  # noqa: E402
from wsserver import Server  # noqa: E402

PAGE = "/storage/.kodi/addons/webinterface.livingroom.pad"


def log(msg):
    print(msg, flush=True)


def main():
    ap = argparse.ArgumentParser(description="Phone pads for the TV, outside Kodi")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--page", default=PAGE, help="the pad page's folder, served on the same port")
    args = ap.parse_args()
    hub = Hub(log)
    server = Server(args.port, hub, log, files=args.page if os.path.isdir(args.page) else None)
    server.start()
    log("listening on port %d" % args.port)
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    while not stop.wait(10):
        hub.tidy()
    server.stop()
    hub.close()
    log("stopped")


if __name__ == "__main__":
    main()
