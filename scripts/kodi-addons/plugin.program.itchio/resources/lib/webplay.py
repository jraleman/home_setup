#!/usr/bin/env python3
"""A browser game on the TV while Kodi steps aside. No Kodi imports.

On LibreELEC, Kodi draws straight to the screen and nothing else can while
it runs. So the itch.io add-on starts this with systemd-run (unit
livingroom-play), which keeps it running when Kodi stops, and starts Kodi
when the unit ends, even if this script dies:

    python3 -I webplay.py play --title T (--url URL | --local PATH) [--size WxH] [--cover IMG]
    python3 -I webplay.py stop        end the game now (the phone pad's Home does this)
    python3 -I webplay.py restore     put Kodi's CEC start-up setting back (Kodi stopped)

play:
 1. Kodi stops.
 2. The web player container starts (image livingroom-web-player, from
    ../web-player): cage, a screen for one app, with Chromium in kiosk mode
    on the connected HDMI port, given the GPU, sound, the input devices and
    udev. It opens the game's itch.io player (--url) or a game we own,
    downloaded under /storage/itch-games/web (--local), scaled to fit.
    Port 8080, the web remote's (Kodi's web server, stopped), answers with
    a stand-in page (standin.py): what's on, End the game, the Gamepad.
 3. Any of these ends the game:
      - End the game on that page,
      - Home on a phone pad (the pad service sends SIGUSR1, see PID),
      - Select + Start held 2 seconds on any controller,
      - Back on the TV remote (CEC), or the TV turning off,
      - a new emergency alert (Emergency Alerts' own check, every 5 minutes),
      - the game or the browser closing.
 4. Kodi starts again, always. If the TV was turned off, Kodi's CEC setting
    "Devices to power on during startup" is set to none first, so Kodi
    doesn't turn it back on; the next play (or `restore`) puts it back.
"""
import argparse
import glob
import importlib.util
import json
import os
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python3 -I leaves it out
import standin  # noqa: E402

PID = "/run/livingroom-play.pid"          # the pad service signals this process
IMAGE = "livingroom-web-player"
CONTAINER = "livingroom-web"
DOCKERS = ["/storage/.kodi/addons/service.system.docker/bin/docker", "/usr/bin/docker"]
DATA = "/storage/itch-games"
ART = DATA + "/art"                       # covers the stand-in page may show
PROFILE = DATA + "/web-player/profile"    # Chromium's profile: browser saves survive
WEB_GAMES = DATA + "/web"
WAKE_BACKUP = DATA + "/play/cec-wake.json"
PERIPHERALS = "/storage/.kodi/userdata/peripheral_data"
WAKE_NONE = "231"                         # Kodi's "None" for wake_devices
OSD_NAME = "Living Room TV"
ALERTS = "/storage/.kodi/addons/service.livingroom.alerts/alerts.py"
ALERTS_SEEN = "/storage/.kodi/userdata/addon_data/service.livingroom.alerts/seen.json"
ALERT_EVERY = 300
COMBO_HOLD = 2.0
EV_KEY, BTN_SELECT, BTN_START = 0x01, 0x13A, 0x13B
EVENT = struct.Struct("llHHi")            # struct input_event
CEC_BACK = 0x0D                           # CEC "Back" (called Exit before CEC 2.0)


def log(msg):
    print(msg, flush=True)


def run(cmd, timeout=30, **kw):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kw)
    except (OSError, subprocess.SubprocessError) as e:
        log("%s: %s" % (cmd[0], e))
        return None


def docker():
    return next((p for p in DOCKERS if os.path.exists(p)), shutil.which("docker"))


# ---- the screen and the TV ------------------------------------------------------------
def hdmi():
    """(DRM card, HDMI port 0 or 1) of the port with the TV on it."""
    for status in sorted(glob.glob("/sys/class/drm/card*-HDMI-A-*/status")):
        try:
            with open(status) as f:
                if f.read().strip() != "connected":
                    continue
        except OSError:
            continue
        card, _, port = os.path.basename(os.path.dirname(status)).partition("-HDMI-A-")
        return "/dev/dri/" + card, max(0, int(port) - 1)
    return None, 0


def kodi_active():
    r = run(["systemctl", "is-active", "kodi.service"])
    return bool(r) and r.stdout.strip() in ("active", "activating", "deactivating")


def kodi_stop():
    run(["systemctl", "stop", "kodi.service"], timeout=90)
    return not kodi_active()


def kodi_start():
    run(["systemctl", "--no-block", "start", "kodi.service"])


def _wake_settings():
    """(file, text, match) for Kodi's CEC "power on during startup" settings."""
    for path in glob.glob(os.path.join(PERIPHERALS, "*.xml")):
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except OSError:
            continue
        tag = re.search(r'<setting\b[^>]*\bid="wake_devices"[^>]*>', text)
        if tag:
            val = re.search(r'\bvalue="([^"]*)"', tag.group(0))
            if val:
                yield path, text, tag, val


def _set_wake(path, text, tag, val, value):
    new_tag = tag.group(0)[:val.start()] + 'value="%s"' % value + tag.group(0)[val.end():]
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text[:tag.start()] + new_tag + text[tag.end():])
    os.replace(path + ".tmp", path)


def wake_off():
    """Kodi mustn't turn the TV back on as it starts: it was turned off."""
    try:
        with open(WAKE_BACKUP) as f:
            backup = json.load(f)
    except (OSError, ValueError):
        backup = {}
    for path, text, tag, val in _wake_settings():
        if val.group(1) != WAKE_NONE:
            backup.setdefault(path, val.group(1))
            _set_wake(path, text, tag, val, WAKE_NONE)
            log("Kodi won't wake the TV on this start (%s)" % os.path.basename(path))
    if backup:
        os.makedirs(os.path.dirname(WAKE_BACKUP), exist_ok=True)
        with open(WAKE_BACKUP, "w") as f:
            json.dump(backup, f)


def wake_restore():
    """Put the setting back (only while Kodi is stopped: it keeps its own copy)."""
    try:
        with open(WAKE_BACKUP) as f:
            backup = json.load(f)
    except (OSError, ValueError):
        return
    for path, text, tag, val in _wake_settings():
        if path in backup:
            _set_wake(path, text, tag, val, backup[path])
            log("put Kodi's CEC start-up setting back (%s)" % os.path.basename(path))
    os.remove(WAKE_BACKUP)


class Cec(threading.Thread):
    """While Kodi is stopped, this is the TV's playback device: it stays the
    active source (so the TV keeps showing the Pi) and listens for Back and
    for the TV turning off."""

    def __init__(self, dev, finish):
        super().__init__(name="cec", daemon=True)
        self.dev, self.finish = dev, finish
        self.proc = None
        self.phys = None

    def setup(self):
        if not shutil.which("cec-ctl") or not os.path.exists(self.dev):
            return False
        r = run(["cec-ctl", "-d", self.dev, "--playback", "-o", OSD_NAME], timeout=15)
        if not r or r.returncode:
            log("CEC: couldn't set up %s" % self.dev)
            return False
        m = re.search(r"Physical Address\s*:\s*([0-9a-f]\.[0-9a-f]\.[0-9a-f]\.[0-9a-f])", r.stdout)
        self.phys = m.group(1) if m else None
        return True

    def active_source(self):
        if self.phys and self.phys != "f.f.f.f":
            run(["cec-ctl", "-d", self.dev, "--to", "15", "--active-source", "phys-addr=" + self.phys], timeout=10)

    def run(self):
        try:
            self.proc = subprocess.Popen(["cec-ctl", "-d", self.dev, "-m"], stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, text=True)
        except OSError as e:
            log("CEC: %s" % e)
            return
        pressed = False
        for line in self.proc.stdout:
            if "USER_CONTROL_PRESSED" in line:
                pressed = True
                continue
            if pressed and "ui-cmd" in line:
                pressed = False
                code = re.search(r"\(0x([0-9a-f]{2})\)", line)
                if code and int(code.group(1), 16) == CEC_BACK:
                    self.finish("Back on the TV remote")
                continue
            pressed = False
            if "STANDBY (0x36)" in line and "Received from TV" in line:
                self.finish("the TV was turned off")

    def close(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        run(["cec-ctl", "-d", self.dev, "--clear"], timeout=10)   # Kodi sets its own up


# ---- controllers ---------------------------------------------------------------------------
def joysticks():
    """/dev/input/event* of every gamepad (the devices that also have a js handler)."""
    found = []
    try:
        with open("/proc/bus/input/devices") as f:
            blocks = f.read().split("\n\n")
    except OSError:
        return found
    for b in blocks:
        m = re.search(r"^H: Handlers=(.*)$", b, re.M)
        if m and re.search(r"\bjs\d+", m.group(1)):
            ev = re.search(r"\b(event\d+)", m.group(1))
            if ev:
                found.append("/dev/input/" + ev.group(1))
    return found


class Pads(threading.Thread):
    """Select + Start held COMBO_HOLD seconds on any controller ends the game.
    Reads the pads alongside the browser (nothing is grabbed)."""

    def __init__(self, finish, stop):
        super().__init__(name="pads", daemon=True)
        self.finish, self.stop = finish, stop

    def run(self):
        fds, down, since, scanned = {}, {}, None, 0
        while not self.stop.is_set():
            if time.monotonic() - scanned > 2:
                scanned = time.monotonic()
                for path in joysticks():
                    if path not in fds.values():
                        try:
                            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
                        except OSError:
                            continue
                        fds[fd], down[fd] = path, set()
            try:
                ready, _, _ = select.select(list(fds), [], [], 0.25)
            except (OSError, ValueError):
                ready = []
            for fd in ready:
                try:
                    data = os.read(fd, EVENT.size * 64)
                except OSError:
                    os.close(fd)
                    fds.pop(fd, None)
                    down.pop(fd, None)
                    continue
                for i in range(0, len(data) - EVENT.size + 1, EVENT.size):
                    _s, _us, etype, code, value = EVENT.unpack_from(data, i)
                    if etype == EV_KEY and code in (BTN_SELECT, BTN_START):
                        (down[fd].add if value else down[fd].discard)(code)
            held = any({BTN_SELECT, BTN_START} <= keys for keys in down.values())
            if not held:
                since = None
            elif since is None:
                since = time.monotonic()
            elif time.monotonic() - since >= COMBO_HOLD:
                self.finish("Select + Start on a controller")
                since = None
        for fd in fds:
            os.close(fd)


# ---- emergencies ---------------------------------------------------------------------------------
class Alerts(threading.Thread):
    """Emergency Alerts is part of Kodi, so while Kodi is stopped this runs its
    check (alerts.py): a new emergency ends the game, and Kodi, back on, shows it."""

    def __init__(self, finish, stop):
        super().__init__(name="alerts", daemon=True)
        self.finish, self.stop = finish, stop

    def run(self):
        if not os.path.exists(ALERTS):
            return
        try:
            spec = importlib.util.spec_from_file_location("livingroom_alerts", ALERTS)
            alerts = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(alerts)
        except Exception as e:
            log("alerts: %s" % e)
            return
        wait = 60
        while not self.stop.wait(wait):
            wait = ALERT_EVERY
            try:
                with open(ALERTS_SEEN) as f:
                    seen = json.load(f)
            except (OSError, ValueError):
                seen = {}
            try:
                found = alerts.current(log=lambda m: log("alerts: " + m))
            except Exception as e:
                log("alerts: %s" % e)
                continue
            new = [a for a in found if a["id"] not in seen and not any(r in seen for r in a.get("refs", []))]
            if new:
                self.finish("emergency: " + new[0]["heading"])
                return


# ---- the game ------------------------------------------------------------------------------------
def container_cmd(exe, args, card, port):
    env = {"GAME_TITLE": args.title, "DRM_CARD": card or "", "ALSA_CARD": "vc4hdmi%d" % port}
    if args.local:
        env["GAME_LOCAL"] = args.local
    else:
        env["GAME_URL"] = args.url
    if args.size:
        env["GAME_SIZE"] = args.size
    cmd = [exe, "run", "--rm", "--name", CONTAINER, "--network", "host", "--shm-size", "512m",
           # Chromium's own sandbox needs user namespaces, which Docker's default seccomp blocks
           "--security-opt", "seccomp=unconfined",
           "--device", "/dev/dri", "--device", "/dev/snd",
           # every input device, also pads (and phone pads) that join during the game
           "--device-cgroup-rule", "c 13:* rmw", "-v", "/dev/input:/dev/input",
           "-v", "/run/udev:/run/udev:ro",
           "-v", PROFILE + ":/data", "-v", WEB_GAMES + ":/games:ro"]
    for k, v in env.items():
        cmd += ["-e", "%s=%s" % (k, v)]
    return cmd + [IMAGE]


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def play(args):
    exe = docker()
    if not exe:
        log("no docker")
        return 1
    r = run([exe, "image", "inspect", IMAGE], timeout=20)
    if not r or r.returncode:
        log("the web player image isn't there: build it first")
        return 1
    try:
        with open(PID) as f:
            if alive(int(f.read().strip())):
                log("a game is already on")
                return 1
    except (OSError, ValueError):
        pass
    with open(PID, "w") as f:
        f.write(str(os.getpid()))

    end, why = threading.Event(), []

    def finish(reason):
        if not end.is_set():
            why.append(reason)
            log("ending: " + reason)
            end.set()

    for sig in (signal.SIGUSR1, signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda s, _f: finish("Home on a phone pad" if s == signal.SIGUSR1 else "signal %d" % s))

    card, port = hdmi()
    os.makedirs(PROFILE, exist_ok=True)
    os.makedirs(WEB_GAMES, exist_ok=True)
    stop = threading.Event()
    cec, game, remote = None, None, None
    log("starting %s on HDMI %d (%s)" % (args.title, port + 1, card))
    try:
        if not kodi_stop():
            log("Kodi didn't stop")
            return 1
        wake_restore()
        remote = standin.StandIn(args.title, finish, end, cover=args.cover, log=log)
        if not remote.start():
            remote = None
        run([exe, "rm", "-f", CONTAINER], timeout=30)
        cec = Cec("/dev/cec%d" % port, finish)
        if cec.setup():
            cec.start()
        else:
            cec = None
        game = subprocess.Popen(container_cmd(exe, args, card, port))
        Pads(finish, stop).start()
        Alerts(finish, stop).start()
        started = time.monotonic()
        claimed = False
        while not end.is_set():
            if game.poll() is not None:
                finish("the game closed")
                break
            # once the browser is up, make sure the TV shows the Pi (Kodi said goodbye)
            if cec and not claimed and time.monotonic() - started > 4:
                cec.active_source()
                claimed = True
            end.wait(0.5)
    finally:
        stop.set()
        if game and game.poll() is None:
            run([exe, "stop", "-t", "3", CONTAINER], timeout=30)
            try:
                game.wait(10)
            except subprocess.TimeoutExpired:
                game.kill()
        if cec:
            cec.close()
        if any("turned off" in w for w in why):
            wake_off()
        if remote:
            remote.close()          # Kodi's web server needs the port
        kodi_start()
        try:
            os.remove(PID)
        except OSError:
            pass
        log("Kodi is starting again")
    return 0


def stop_game():
    try:
        with open(PID) as f:
            os.kill(int(f.read().strip()), signal.SIGUSR1)
        return 0
    except (OSError, ValueError):
        log("no game is on")
        return 1


def main():
    ap = argparse.ArgumentParser(description="A browser game on the TV while Kodi steps aside")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("play")
    p.add_argument("--title", default="Game")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--url", help="the game's itch.io player (html-classic.itch.zone)")
    src.add_argument("--local", help="a downloaded game's page, relative to " + WEB_GAMES)
    p.add_argument("--size", help="the size the game is made for, e.g. 960x540")
    p.add_argument("--cover", help="the game's cover, for the stand-in page (inside %s)" % ART)
    sub.add_parser("stop")
    sub.add_parser("restore")
    args = ap.parse_args()
    if args.cmd == "play":
        if args.size and not re.fullmatch(r"\d{2,5}x\d{2,5}", args.size):
            ap.error("--size is WIDTHxHEIGHT")
        if args.local and (args.local.startswith("/") or ".." in args.local.split("/")):
            ap.error("--local is a path inside " + WEB_GAMES)
        if args.cover and not (os.path.realpath(args.cover).startswith(os.path.realpath(ART) + os.sep)
                               and os.path.isfile(args.cover)):
            args.cover = None       # only the catalog's own art; the page does without
        return play(args)
    if args.cmd == "stop":
        return stop_game()
    if kodi_active():
        log("stop Kodi first: it keeps its own copy of the setting")
        return 1
    wake_restore()
    return 0


if __name__ == "__main__":
    sys.exit(main())
