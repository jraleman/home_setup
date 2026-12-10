"""itch.io's API, for the TV's downloads. No Kodi imports.

The key (itch.io -> Settings -> API keys) is the builder's, in
/storage/itch-games/api-key. A free game's files download with the key alone;
one we own (bought, from a bundle) also needs its download key's ID, which
the builder keeps in the catalog ("owned").
"""
import json
import os
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API = "https://api.itch.io"
KEY_FILE = "/storage/itch-games/api-key"
UA = ("Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
CHUNK = 1 << 16


class NoKey(Exception):
    pass


class Cancelled(Exception):
    pass


def read_key(path=KEY_FILE):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def pick(d, *keys, default=None):
    """The API answers in snake_case or camelCase depending on its version."""
    for k in keys:
        if isinstance(d, dict) and d.get(k) is not None:
            return d[k]
    return default


class Api:
    def __init__(self, key=None):
        self.key = key or read_key()
        if not self.key:
            raise NoKey()
        self.auth = None

    def get(self, path, **params):
        """GET a JSON answer. The key goes as "Authorization: <key>" (itch.io's
        own app) or "Bearer <key>" (its server-side docs): the first that works."""
        url = API + path + ("?" + urlencode(params) if params else "")
        forms = [self.auth] if self.auth else ["%s", "Bearer %s"]
        last = None
        for form in forms:
            req = Request(url, headers={"User-Agent": UA, "Authorization": form % self.key})
            try:
                with urlopen(req, timeout=30) as r:
                    out = json.loads(r.read().decode("utf-8"))
            except HTTPError as e:
                last = e
                if e.code in (401, 403):
                    continue
                raise
            errors = pick(out, "errors")
            if errors:
                last = ValueError("; ".join(map(str, errors)))
                if any("auth" in str(x).lower() for x in errors):
                    continue
                raise last
            self.auth = form
            return out
        raise last or ValueError("the API key wasn't accepted")

    def uploads(self, game_id, download_key_id=None):
        params = {"download_key_id": download_key_id} if download_key_id else {}
        return pick(self.get("/games/%d/uploads" % int(game_id), **params), "uploads", default=[]) or []

    def find_upload(self, game_id, name, download_key_id=None):
        """The upload ID for a file, by its file name or display name."""
        for u in self.uploads(game_id, download_key_id):
            if name in (pick(u, "filename"), pick(u, "display_name", "displayName")):
                return pick(u, "id")
        return None

    def download(self, upload_id, dest, download_key_id=None, progress=None):
        """Save an upload to dest. progress(done, total) is called as it goes
        and may raise Cancelled. The address carries the key, so it's never
        logged."""
        params = {"api_key": self.key}
        if download_key_id:
            params["download_key_id"] = download_key_id
        url = API + "/uploads/%d/download?%s" % (int(upload_id), urlencode(params))
        part = dest + ".part"
        try:
            with urlopen(Request(url, headers={"User-Agent": UA}), timeout=60) as r, open(part, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                done = 0
                while True:
                    chunk = r.read(CHUNK)
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
            os.replace(part, dest)
        finally:
            if os.path.exists(part):
                os.remove(part)
