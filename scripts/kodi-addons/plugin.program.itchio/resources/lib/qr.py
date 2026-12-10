"""QR codes as PNG files Kodi can show (a copy of script.livingroom.chat/qr.py:
the itch.io game page uses it for Buy).

The modules come from `qrcode` (script.module.qrcode, from Kodi's repository;
TMDb Helper already installs it). Only its grid is used: the PNG is written
here with zlib, so PIL isn't needed. Without the module, `available()` is
False and the panel shows the address as text only.
"""
import struct
import zlib

try:
    import qrcode
    from qrcode.constants import ERROR_CORRECT_L
except ImportError:            # script.module.qrcode isn't installed
    qrcode = None

INK, PAPER = 20, 255           # grey levels: near-black modules on white


def available():
    return qrcode is not None


def wifi_text(ssid, password, security):
    """What a phone camera reads as "join this Wi-Fi" (the WIFI: scheme).
    security: "WPA" (WPA, WPA2, WPA3), "WEP" or "nopass"."""
    def esc(s):
        for c in '\\;,:"':
            s = s.replace(c, "\\" + c)
        return s
    if security == "nopass":
        return "WIFI:T:nopass;S:%s;;" % esc(ssid)
    return "WIFI:T:%s;S:%s;P:%s;;" % (security, esc(ssid), esc(password))


def make_png(text, path, size):
    """Write `text` as a QR code to `path`: a white square of `size` pixels,
    the quiet zone included, each module a whole number of pixels so the
    edges stay sharp. Low error correction keeps the modules big, which is
    what matters across a room from a clean screen."""
    code = qrcode.QRCode(error_correction=ERROR_CORRECT_L, border=4, box_size=1)
    code.add_data(text)
    code.make(fit=True)
    grid = code.get_matrix()                     # rows of booleans, quiet zone included
    n = len(grid)
    scale = max(1, size // n)
    pad = (size - n * scale) // 2
    side = size if n * scale <= size else n * scale
    blank = bytes([PAPER]) * side
    rows = [blank] * pad
    for line in grid:
        row = bytes([PAPER]) * pad + b"".join(bytes([INK if dark else PAPER]) * scale for dark in line)
        row += bytes([PAPER]) * (side - len(row))
        rows += [row] * scale
    rows += [blank] * (side - len(rows))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    raw = b"".join(b"\x00" + r for r in rows)    # filter 0 on every row
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" +
                chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 0, 0, 0, 0)) +   # 8-bit grey
                chunk(b"IDAT", zlib.compress(raw, 6)) +
                chunk(b"IEND", b""))
