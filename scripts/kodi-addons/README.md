# Kodi add-ons for this setup

Small add-ons written for this setup; they aren't in any Kodi repository.
Three make the first rows of the Home tab
([02 · The Home tab](../../docs/02-pi5-libreelec.md#the-home-tab)); the fourth
is the web remote for phones and computers
([02 · Phones and computers](../../docs/02-pi5-libreelec.md#phones-and-computers)),
and the fifth gives that remote its TV power button.

| Add-on | Row | What it does |
|---|---|---|
| [`plugin.program.weathertile`](plugin.program.weathertile/) | **Weather** (style *Banner*) | Current weather as one banner tile |
| [`plugin.video.continuewatching`](plugin.video.continuewatching/) | **Continue watching** (style *Landscape*) | Recently watched channels and unfinished videos, newest first |
| [`plugin.program.localevents`](plugin.program.localevents/) | **Local events** (style *Landscape*) | Free events in Tempe in the next two weeks |
| [`webinterface.livingroom`](webinterface.livingroom/) | *(web interface)* | The phone-first remote at `http://<TV>:8080` |
| [`script.livingroom.power`](script.livingroom.power/) | *(none)* | Turns the TV on or off over HDMI-CEC, for the web remote's power button |

## Install

From this folder on your computer:

```bash
scp -r plugin.program.weathertile plugin.video.continuewatching plugin.program.localevents script.livingroom.power root@192.168.1.3:/storage/.kodi/addons/
ssh root@192.168.1.3 'kodi-send --action=UpdateLocalAddons'
```

The power add-on is enabled like the others (*Program add-ons → TV Power
(CEC)*), or over the network:

```bash
curl -s -H 'Content-Type: application/json' http://192.168.1.3:8080/jsonrpc \
  -d '{"jsonrpc":"2.0","id":1,"method":"Addons.SetAddonEnabled","params":{"addonid":"script.livingroom.power","enabled":true}}'
```

It needs CEC on in Kodi (*Settings → System → Input → Peripherals → CEC
adapter*, on by default in LibreELEC) and on the TV (LG: *SimpLink*).

Then in Kodi, *Settings → Add-ons → My add-ons*: enable **Weather Tile** and
**Local Events** (Program add-ons) and **Continue Watching** (Video add-ons). Add the rows in
*Skin settings → Customise shortcuts → Widgets* (row source: *Add-ons → …*),
or over SSH with these paths:

| Row | Path | Style |
|---|---|---|
| Weather | `plugin://plugin.program.weathertile/` | Banner |
| Continue watching | `plugin://plugin.video.continuewatching/?reload=$INFO[Window(Home).Property(ContinueWatching.Reload)]` | Landscape |
| Local events | `plugin://plugin.program.localevents/` | Landscape |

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

## Local Events

Free things to do near home, for a Home row: the next two weeks' events,
soonest first. Both sources are in Tempe, well inside 10 miles.

| Source | How it's read | What's kept |
|---|---|---|
| **Tempe Public Library** | Its calendar (Communico) answers JSON: `tempepubliclibrary.libnet.info/eeventcaldata` | Every in-person event (they're free): storytimes, LEGO, crafts, gaming, talks |
| **Downtown Tempe** | No feed, so the cards on `downtowntempe.com/events?d=next30` are read | Dated events: parades, markets, festivals, concerts. Left out: the *Specials and Happy Hours* category, titles with *happy hour*, *dining* or *upcoming shows*, and listings with no date (ongoing promotions) |

The City of Tempe's own calendar (tempe.gov) refuses requests that don't come
from a browser (403), so it can't be used.

- **One tile per event**, at its next date: a weekly storytime shows once,
  with its later dates in the description ("Also: …"). At most 20 library
  events and 10 Downtown ones, so the library's many weekly programmes don't
  push a parade off the end of the row; 30 in all.
- **The tile** (960×540, drawn with Pillow) has the date big on the left (day,
  number, month, time) in the theme's navy and rust, readable from the couch,
  and the event's picture on the right, over a blurred copy of it. Without a
  picture, the title goes there instead. The skin shows the title, date,
  place and summary above the row.
- **OK** opens the details: date and time, place, ages, every date it's on,
  the full description (for Downtown events it's read from the event's page
  then) and the link.
- **Fetched at most every 3 hours** (`events.json` in the add-on's data
  folder); Home reloads the row each time it opens, so in between it comes
  from that file. Offline, the last list stays. Pictures are downloaded once;
  tiles and pictures no event uses any more are deleted.
- The sources, how far ahead, the limits and the words to leave out are at
  the top of [`events.py`](plugin.program.localevents/events.py). It runs on a
  computer too, to see what the row will show: `python3 events.py`.
- If a site changes its pages, that source is skipped (the reason is in
  Kodi's log, `[localevents]`) and the other still shows.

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
| `index.html` | The page: Now playing, Home / Remote / Send, the pop-up keyboard, and its icons (inline SVG) |
| `app.css` | The look: navy velvet and rust corduroy like the couch, the TV's aurora behind; phone, tablet and computer layouts |
| `app.js` | Everything it does, through Kodi's JSON-RPC at `/jsonrpc` on the same address, so it needs no settings |
| `fonts/rubik.woff2`, `fonts/OFL.txt` | The Rubik typeface (Latin), served from the TV so it works offline; SIL Open Font License |
| `manifest.json`, `icon.png`, `icon-192.png` | *Add to Home Screen* name and icons |

How it works:

- **Live updates** come over Kodi's WebSocket (`ws://<TV>:9090/jsonrpc`):
  `Player.*` notifications refresh Now playing at once,
  `Application.OnVolumeChanged` moves the volume, and `Input.OnInputRequested`
  opens the pop-up keyboard. It reconnects by itself. Without port 9090 the page
  falls back to asking every 2 seconds (5 with the WebSocket, to keep the
  progress honest), and the volume every 10. Nothing is asked while the page
  is hidden.
- **Now playing** reads `Player.GetItem` and `Player.GetProperties`, including
  subtitles and audio tracks (`Player.SetSubtitle`, `Player.SetAudioStream`).
  Seeking is `Player.Seek` by percentage; the queue is the video playlist
  (`Playlist.GetProperties`, `Player.GoTo`). For a Live TV channel,
  `PVR.GetChannelDetails` gives what's on now and next; its times are worked out
  from "seconds in" and the length, so the TV's time zone doesn't matter.
- **YouTube live streams** reach Kodi as a "video" with a short window that
  slides or grows (`live: false`, a 30-second total, a position that steps
  back). The page spots that and shows them as live.
- **Home rows** come from `ROWS` at the top of `app.js`: Continue watching
  reads the Continue Watching add-on's folder (`Files.GetDirectory`), the rest
  are Live TV channel groups by name (`PVR.GetChannels`). A group that doesn't
  exist is skipped. Tapping a tile calls `Player.Open` with the channel.
  **Find a channel** loads every channel once (`channelgroupid: "alltv"`, kept
  for 10 minutes) and searches it in the browser.
- **Artwork** all goes through Kodi's image cache (`/image/image://…`),
  channel logos from other websites included: they load from the TV, and the
  page can look at their pixels. Kodi sends these pictures **without a
  `Content-Type`**, which Safari on iPhone won't show (other browsers guess),
  so the page fetches each one, sets its type from its first bytes, and shows
  it from a `blob:` URL. Only pictures on screen or close to it are fetched,
  six at a time (an `IntersectionObserver`, instead of `loading="lazy"`); the
  last 500 are kept. Tiles are `<button>`s, and Safari's engine (every iPhone
  browser) gives buttons `align-items: flex-start`, so the tile says
  `align-items: stretch` and its picture box is 16:9 from `padding-bottom`:
  without that, the box was 0 px wide on iPhone and no picture showed. Channel logos are fitted inside the tile, and
  a logo that's mostly dark and see-through (black on navy would vanish) gets a
  light plate behind it, remembered in the browser. YouTube-based channels and
  programme pictures fill the tile.
- **Restart** (the ⟳ button in the header) opens a dialog that asks first,
  with Cancel focused: *Restart Kodi* sends `Application.Quit`, and LibreELEC
  starts Kodi again 2 seconds later (`kodi.service` has `Restart=always`);
  *Restart the Raspberry Pi* sends `System.Reboot`. Kodi may drop the
  connection before answering, so a network error right then counts as done.
  Until the TV answers again (at most 1½ or 3 minutes), the offline banner
  says it's restarting instead of "Can't reach the TV", then a toast says
  it's back.
- **TV power** (the ⏻ button in the header) works like the power button on
  the TV's remote: one tap turns the TV off if it's on, on if it's off. It runs
  the [`script.livingroom.power`](script.livingroom.power/) add-on with
  `Addons.ExecuteAddon` and `toggle`. Kodi's JSON-RPC has no CEC call, so the
  add-on asks the TV for its power state over CEC (`cec-ctl
  --give-device-power-status`, alongside Kodi's own CEC connection) and runs
  Kodi's `CECStandby` or `CECActivateSource` (wakes the TV and switches it to
  Kodi). It leaves the TV's state in the Home window property
  `LivingRoom.TVPower`, which the page reads (`XBMC.GetInfoLabels`) to light
  the button: orange with a green dot when the TV is on, dim when it's off,
  pulsing while it switches. The page asks for the state once a minute
  (`status`). Kodi keeps running while the TV is off, so the page keeps
  working; with this setup's CEC settings, turning the TV off stops playback.
  Without the add-on the button says it's missing.
- **CC** on the compact now-playing bar (phones and tablets) opens the
  subtitles menu in one tap, so it's within reach on every tab. It only shows
  when what's playing has subtitles, and is orange while they're on.
- **Menus** (subtitles, audio track) are one `<dialog>`: a sheet
  from the bottom on phones, a popover by its button from 600 px wide. They
  replace `<select>` lists, which can't be styled and open the system picker
  wheel on iPhone. A menu redraws itself when the TV changes something (a new
  subtitle track), only when it differs. Its box is sized by its content: with
  `flex: 1` inside, Safari's engine (every iPhone browser) made it 0 px tall.
- **Subtitle size and style** are Kodi's own settings (`Settings.SetSettingValue`),
  so they apply to everything played on the TV and change on screen straight
  away. Sizes: `subtitles.fontsize` 34 / 42 (Kodi's default) / 52 / 62.
  Styles: *Classic* (white, black outline: Kodi's default), *Yellow*, *Boxed*
  (`subtitles.backgroundtype` 2, a 75% black box) and *Shadow* (type 1). The
  background type is set first: Kodi refuses changes to the colours that don't
  go with the current background (they're hidden in its own settings too).
  *Settings → Player → Subtitles* on the TV still has every option; a style
  set up there that isn't one of these four shows with none ticked.
- **Remote** sends `Input.*` (arrows, Select, Back, Home, ContextMenu, Info),
  `GUI.ActivateWindow` (TV guide, channels) and `Input.SendText`: with
  `done: false` while you type, so the TV's text box follows along, and
  `done: true` on *Send*. The swipe pad turns each finger-width of travel into
  one arrow press.
- **Send** turns YouTube links (`youtu.be/…`, `watch?v=`, `/shorts/`,
  `/live/`) into `plugin://plugin.video.youtube/play/?video_id=…` for the
  official YouTube add-on, and plays other `http(s)` links directly (or adds
  them with `Playlist.Add`). Recent links stay in the browser
  (`localStorage`), not on the TV. Opening `…:8080/?send=<link>` plays a link
  straight away. Messages use `GUI.ShowNotification`.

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
