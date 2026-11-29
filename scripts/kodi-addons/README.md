# Kodi add-ons for this setup

Small add-ons written for this setup; they aren't in any Kodi repository.
Two make the first rows of the Home tab
([02 · The Home tab](../../docs/02-pi5-libreelec.md#the-home-tab)); the third
is the web remote for phones and computers
([02 · Phones and computers](../../docs/02-pi5-libreelec.md#phones-and-computers)).

| Add-on | Row | What it does |
|---|---|---|
| [`plugin.program.weathertile`](plugin.program.weathertile/) | **Weather** (style *Banner*) | Current weather as one banner tile |
| [`plugin.video.continuewatching`](plugin.video.continuewatching/) | **Continue watching** (style *Landscape*) | Recently watched channels and unfinished videos, newest first |
| [`webinterface.livingroom`](webinterface.livingroom/) | *(web interface)* | The phone-first remote at `http://<TV>:8080` |

## Install

From this folder on your computer:

```bash
scp -r plugin.program.weathertile plugin.video.continuewatching root@192.168.1.3:/storage/.kodi/addons/
ssh root@192.168.1.3 'kodi-send --action=UpdateLocalAddons'
```

Then in Kodi, *Settings → Add-ons → My add-ons*: enable **Weather Tile**
(Program add-ons) and **Continue Watching** (Video add-ons). Add the rows in
*Skin settings → Customise shortcuts → Widgets* (row source: *Add-ons → …*),
or over SSH with these paths:

| Row | Path | Style |
|---|---|---|
| Weather | `plugin://plugin.program.weathertile/` | Banner |
| Continue watching | `plugin://plugin.video.continuewatching/?reload=$INFO[Window(Home).Property(ContinueWatching.Reload)]` | Landscape |

To update an add-on, copy its folder again and restart Kodi.

## Weather Tile

Reads the weather Kodi already has, from your weather add-on (e.g.
Open-Meteo, *Settings → Services → Weather*), and draws a navy banner with
the condition icon, temperature, conditions, today's high/low, "feels like"
and location, using Pillow (included in LibreELEC) and the skin's Inter font.
Pressing **OK** opens Kodi's weather screen.

- It redraws each time Home loads, so it's as current as Kodi's weather
  (refreshed about every 30 minutes).
- The image is sized for Arctic Fuse 2's banner tile (about 5.7:1). Kodi
  caches images by name, so each new reading gets its own file in the
  add-on's data folder and older ones are deleted.
- No weather yet (first start, no weather add-on): the tile says "Weather not
  loaded yet".

## Continue Watching

Builds a Google TV-style row, newest first, from three places:

1. **TV channels you watched**: Kodi's own last-watched times (its TV
   database, read directly).
2. **YouTube-based Live TV channels** (Phineas and Ferb TV, Panamá's
   stations…). Kodi doesn't record these as watched, because their playback is
   handed to a video, so Grayjay's play-latest patch
   ([`grayjay-kodi-03-play-latest.patch`](../patches/grayjay-kodi-03-play-latest.patch))
   writes `recent_channels.json` in Grayjay's data folder instead.
3. **Videos you didn't finish** in Grayjay (`watch_state.json`): watched for
   at least 30 seconds and less than 95%.

Selecting a channel tunes it; selecting a video resumes it in Grayjay. Channel
tiles show the channel logo, plus the current programme when Kodi's guide
database has it (Kodi only writes that every so often).

**Keeping the row fresh:** Kodi only reloads a home-screen row when its path
changes. The add-on's background service sets
`Window(Home).Property(ContinueWatching.Reload)` three seconds after playback
stops, and the row's path includes it, so the row is up to date when you're
back on Home. Its items' paths change with each reload too, so the row starts
at the newest item instead of staying scrolled where it was.

> The row never calls into Kodi (JSON-RPC) while loading: a first version
> did, asking for each channel's current programme, and that froze Kodi when
> the row reloaded as playback stopped. Only selecting a channel uses JSON-RPC
> (`Player.Open`).

## Living Room TV web remote

A web interface add-on: Kodi serves its files at `http://<TV>:8080` when it's
chosen in *Settings → Services → Control → Web interface*. Install it as in
[02 · The Living Room TV web remote](../../docs/02-pi5-libreelec.md#the-living-room-tv-web-remote).

| File | What it is |
|---|---|
| `index.html`, `app.css` | The page: Now playing bar, Home / Remote / Send tabs, navy and rust theme |
| `app.js` | Everything it does, through Kodi's JSON-RPC at `/jsonrpc` on the same address, so it needs no settings |
| `manifest.json`, `icon.png`, `icon-192.png` | *Add to Home Screen* name and icons |

How it works:

- **Now playing** asks Kodi what's playing every 2 seconds (only while the
  page is open and visible), and the volume every 10.
- **Home rows** come from `ROWS` at the top of `app.js`: Continue watching
  reads the Continue Watching add-on's folder (`Files.GetDirectory`), the rest
  are Live TV channel groups by name (`PVR.GetChannels`). A group that doesn't
  exist is skipped. Tapping a tile calls `Player.Open` with the channel.
  Channel logos are fitted inside the tile; YouTube-based channels and
  programme pictures fill it.
- **Remote** sends `Input.*` (arrows, Select, Back, Home, ContextMenu, Info),
  `GUI.ActivateWindow` (TV guide, channels) and `Input.SendText` for typing.
- **Send** turns YouTube links (`youtu.be/…`, `watch?v=`, `/shorts/`,
  `/live/`) into `plugin://plugin.video.youtube/play/?video_id=…` for the
  official YouTube add-on, and plays other `http(s)` links directly. Recent
  links stay in the browser (`localStorage`), not on the TV. Opening
  `…:8080/?send=<link>` plays a link straight away.

To change it, edit the files here and copy the folder again; no Kodi restart
needed, just reload the page.

> No password: anyone on your Wi-Fi can use it, same as the remote apps.
> Never forward port 8080 on the router.

## Fix the YouTube add-on's home rows

The official YouTube add-on 7.4.4 crashes when one of its folders is used as a
home-screen row (`AttributeError: 'bool' object has no attribute
'startswith'` in the log): for a row there's no current folder, and Kodi
returns `False` instead of a path. The *YouTube* and *Subscriptions* rows then
stay empty. [`youtube-7.4.4-home-rows.patch`](../patches/youtube-7.4.4-home-rows.patch)
adds a two-line guard. LibreELEC has no `patch` tool, so apply it with Python
(running it twice is harmless):

```bash
ssh root@192.168.1.3 'python3 - <<EOF
p = "/storage/.kodi/addons/plugin.video.youtube/resources/lib/youtube_plugin/kodion/context/xbmc/xbmc_context.py"
s = open(p).read()
a = "    def is_plugin_path(self, uri, uri_path=\x27\x27, partial=False):\n"
guard = "        if not isinstance(uri, str):\n            return False\n"
if a in s and "if not isinstance(uri, str)" not in s:
    open(p, "w").write(s.replace(a, a + guard))
    print("patched")
EOF'
```

An update of the YouTube add-on replaces the file: run the command again.
Newer versions may fix this themselves; if the line isn't found, nothing is
changed.
