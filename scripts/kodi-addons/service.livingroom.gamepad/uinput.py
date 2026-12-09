"""A gamepad made with Linux uinput: what Kodi sees when a phone plays.

Kodi (peripheral.joystick) finds it like any USB pad. It numbers a pad's
buttons by their key codes, lowest first, and its axes the same way, so the
twelve buttons here are joystick buttons 0-11 in the order of BUTTON_INDEX,
the left stick is axes 0 (left/right) and 1 (up/down), and the right stick
axes 2 and 3 (AXES).
"""
import fcntl
import os
import struct
import threading

EV_SYN, EV_KEY, EV_ABS = 0x00, 0x01, 0x03
SYN_REPORT = 0
ABS_X, ABS_Y, ABS_RX, ABS_RY = 0x00, 0x01, 0x03, 0x04
AXIS_MAX = 32767

UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_SET_ABSBIT = 0x40045567
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502
BUS_VIRTUAL = 0x06

# The page's buttons, in the bit order of its messages ("b"): Nintendo labels,
# so A is the right-hand face button and B the bottom one.
BITS = [
    ("a", 0x131),        # BTN_EAST
    ("b", 0x130),        # BTN_SOUTH
    ("x", 0x133),        # BTN_NORTH
    ("y", 0x134),        # BTN_WEST
    ("l", 0x136),        # BTN_TL
    ("r", 0x137),        # BTN_TR
    ("select", 0x13A),   # BTN_SELECT
    ("start", 0x13B),    # BTN_START
    ("up", 0x220),       # BTN_DPAD_UP
    ("down", 0x221),     # BTN_DPAD_DOWN
    ("left", 0x222),     # BTN_DPAD_LEFT
    ("right", 0x223),    # BTN_DPAD_RIGHT
]
# the joystick button number Kodi gives each one
BUTTON_INDEX = {name: sorted(code for _, code in BITS).index(code) for name, code in BITS}
BUTTON_COUNT = len(BITS)
# the sticks, in the order of set()'s arguments: Kodi numbers them 0-3 this way
AXES = [ABS_X, ABS_Y, ABS_RX, ABS_RY]
AXIS_COUNT = len(AXES)

_EVENT = struct.Struct("llHHi")   # struct input_event: timeval, type, code, value


def _event(etype, code, value):
    return _EVENT.pack(0, 0, etype, code, value)


class Pad:
    """One virtual gamepad. set() takes the phone's whole state each time."""

    def __init__(self, name):
        self.name = name
        self._lock = threading.Lock()
        self._bits = 0
        self._axes = [0] * AXIS_COUNT
        self._fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        try:
            fcntl.ioctl(self._fd, UI_SET_EVBIT, EV_KEY)
            fcntl.ioctl(self._fd, UI_SET_EVBIT, EV_ABS)
            for _, code in BITS:
                fcntl.ioctl(self._fd, UI_SET_KEYBIT, code)
            for axis in AXES:
                fcntl.ioctl(self._fd, UI_SET_ABSBIT, axis)
            absmax, absmin = [0] * 64, [0] * 64
            for axis in AXES:
                absmax[axis], absmin[axis] = AXIS_MAX, -AXIS_MAX
            # struct uinput_user_dev: name, input_id, ff_effects_max, absmax/min/fuzz/flat
            dev = struct.pack("80sHHHHI", name.encode()[:79], BUS_VIRTUAL, 0, 0, 1, 0)
            dev += struct.pack("64i", *absmax) + struct.pack("64i", *absmin)
            dev += struct.pack("64i", *([0] * 64)) * 2
            os.write(self._fd, dev)
            fcntl.ioctl(self._fd, UI_DEV_CREATE)
        except OSError:
            os.close(self._fd)
            raise

    def set(self, bits, x, y, rx=0, ry=0):
        """bits: the BITS that are down; x, y: the left stick and rx, ry the
        right one, -1000..1000 (y down)."""
        bits &= (1 << BUTTON_COUNT) - 1
        axes = [max(-1000, min(1000, int(v))) * AXIS_MAX // 1000 for v in (x, y, rx, ry)]
        with self._lock:
            if self._fd is None:
                return
            out = []
            changed = bits ^ self._bits
            for i, (_, code) in enumerate(BITS):
                if changed & (1 << i):
                    out.append(_event(EV_KEY, code, (bits >> i) & 1))
            for code, value, was in zip(AXES, axes, self._axes):
                if value != was:
                    out.append(_event(EV_ABS, code, value))
            if not out:
                return
            out.append(_event(EV_SYN, SYN_REPORT, 0))
            os.write(self._fd, b"".join(out))
            self._bits, self._axes = bits, axes

    def release(self):
        self.set(0, 0, 0, 0, 0)

    def close(self):
        try:
            self.release()
        except OSError:
            pass
        with self._lock:
            if self._fd is None:
                return
            try:
                fcntl.ioctl(self._fd, UI_DEV_DESTROY)
            except OSError:
                pass
            os.close(self._fd)
            self._fd = None
