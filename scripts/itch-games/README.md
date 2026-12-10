# itch.io games

An **itch.io** shelf on the TV's **Games** menu: indie games the house can
play with its four controllers and with phones as gamepads. The plan, and
why it's built this way, is in
[`docs/ideas/itch-io-games.md`](../../docs/ideas/itch-io-games.md).

| Row on Games | What | Plays in |
|---|---|---|
| **Homebrew** | New games for the Game Boy, Game Boy Color, GBA, NES, SNES, Mega Drive, Master System and Game Gear. The systems take turns | Kodi's RetroPlayer, with that system's emulator |
| **Play in browser** | Browser games that work with a gamepad, PICO-8 and TIC-80 games | Chromium, full screen, while Kodi steps aside |
| **Games** | Your game sources; the itch.io folder, where downloaded games go, is one | RetroPlayer |
| **Browse** | **All games** and **itch.io** tiles. itch.io opens the whole shelf: *Ready to play*, by system, *Play in browser*, *My library*, *Two players or more*, by genre, *Search* | |

Games on this TV come first in their row (last played first), marked
**On this TV** in their details, then games you own on itch.io (**In your
library**), then the rest. So there are no *Ready to play* or *My library*
rows: they'd be empty until the API key is there and something is
downloaded, and Arctic Fuse 2 shows a *No Results* card in an empty row
(its setting to hide empty rows applies to every tab, and the skin warns
against it). Both are folders behind the itch.io tile. Decided 2026-12-09.

**OK** plays a game. A console game is downloaded the first time (ROMs are
small, a few seconds) and played with its system's emulator; Kodi installs
the emulator first if it's missing, after asking on the TV. **Long OK**
(the context menu) has *About this game*, *Remove from the TV* and *Buy or
support*. A game's page shows its cover, who made it, the description, how
many can play and which controllers work, with **Play**, **Remove** and
**Buy** (or **Support**, for free games).

**Nothing is bought on the TV.** Buy shows a QR code for the game's itch.io
page; scan it with a phone and buy it there. Paid games are on the shelf
(OK opens their page with the QR code), and once bought they move to the
front of their row, marked **In your library**, after the next daily run.

Three parts:

| Part | Where | What |
|---|---|---|
| [`build-itch-games.py`](build-itch-games.py) | `/storage/itch-games/` on the Pi, daily (`itch-games.timer`) | Reads itch.io's browse feeds and each game's page, keeps what runs here, and writes `catalog.json` and the artwork, so the TV never waits on itch.io |
| [`plugin.program.itchio`](../kodi-addons/plugin.program.itchio/) | Kodi add-on | The rows, the Browse screen, the game page; downloads and plays |
| [`games-menu.py`](games-menu.py) | Run once on the Pi | Puts the rows on the Games menu item |

## Which games

All of them. On 2026-12-09 the house decided not to review games one by one
(unlike Break Time's memes): every game the feeds list shows. **That includes
adult games**: itch.io's public feeds list them (its NSFW feed answered with
36 games), so one tagged for, say, the Game Boy reaches the shelf. When a
game's maker marks it adult (itch.io then asks visitors for their birthdate),
the TV shows **18+** next to its price, on its row and its page; the setting
`hide_adult` takes all of those off. A game or a tag can also be left out by
hand (`exclude`, `exclude_tags`, below).

**Homebrew** comes from itch.io's browse feeds for each system
(`https://itch.io/games/tag-nes.xml` and so on, about 36 games a page, the
most popular first; the list is in the settings). A game counts when its page
offers a ROM file for one of the systems:

| System | Files | Emulator (installed when first needed) |
|---|---|---|
| Game Boy | `.gb` | Gambatte (`game.libretro.gambatte`) |
| Game Boy Color | `.gbc` | Gambatte |
| Game Boy Advance | `.gba` | mGBA (`game.libretro.mgba`) |
| NES | `.nes` | Nestopia (`game.libretro.nestopia`) |
| Super Nintendo | `.sfc`, `.smc` | Snes9x (`game.libretro.snes9x`) |
| Mega Drive | `.md`, `.gen`, `.smd`, and `.bin` from the Mega Drive feeds | Genesis Plus GX (`game.libretro.genplus`) |
| Master System | `.sms` | Genesis Plus GX |
| Game Gear | `.gg` | Genesis Plus GX |

One emulator per system, so Kodi never asks which one to use (the add-on
names it when it starts a game). Files offered only "if you pay $N or more"
don't count; README and changelog files (`CHANGELOG.md` isn't a Mega Drive
game) and anything under 8 kB don't either.

Many games name their files on the page ("Böbl ROM (Version 1.2)") or put the
ROM in a zip. Those need the **API key**: with it, the builder reads each
game's real file list and looks inside zips up to 32 MB (each zip is fetched
once). Without it, only games whose page shows a ROM's file name are on the
shelf, and nothing can be downloaded.

**Play in browser** comes from the feeds for browser games with gamepad
support, PICO-8 games and TIC-80 games. A game counts when its page embeds a
player and lists a gamepad among its inputs (PICO-8 and TIC-80 players always
take one). A browser game that also offers a ROM goes to Homebrew instead: it
plays better in RetroPlayer.

**Your library** (with the API key) is every game you own
(`/profile/owned-keys`, all pages) that offers a ROM, or an HTML game with a
gamepad among its inputs. Those download with their download key; HTML games
are unpacked into `/storage/itch-games/web/` and served from the Pi.

## Install on the Pi

From the `scripts` folder on your computer:

```bash
scp itch-games/build-itch-games.py itch-games/itch-games.example.json itch-games/games-menu.py \
    itch-games/itch-games.service itch-games/itch-games.timer root@192.168.1.3:/storage/
scp -r kodi-addons/plugin.program.itchio kodi-addons/plugin.program.browsetile root@192.168.1.3:/storage/.kodi/addons/
ssh root@192.168.1.3 '
  mkdir -p /storage/itch-games /storage/emulators/itch.io /storage/.config/system.d
  mv /storage/build-itch-games.py /storage/games-menu.py /storage/itch-games/
  mv /storage/itch-games.example.json /storage/itch-games/itch-games.json
  mv /storage/itch-games.service /storage/itch-games.timer /storage/.config/system.d/
  systemctl daemon-reload
  kodi-send --action=UpdateLocalAddons
'
curl -s -H 'Content-Type: application/json' http://192.168.1.3:8080/jsonrpc \
  -d '{"jsonrpc":"2.0","id":1,"method":"Addons.SetAddonEnabled","params":{"addonid":"plugin.program.itchio","enabled":true}}'
```

The **API key**: on itch.io, *Settings → API keys → Generate new API key*.
Put it on the Pi only (never in this repo):

```bash
ssh root@192.168.1.3 'umask 077; cat > /storage/itch-games/api-key'   # paste the key, Enter, Ctrl-D
```

Fill the shelf (the first run reads every game's page, a few seconds apart:
about 30 minutes) and turn on the daily refresh:

```bash
ssh root@192.168.1.3 '
  systemctl start itch-games.service          # first run; watch it with journalctl -fu itch-games
  systemctl enable --now itch-games.timer     # then daily at 04:40
'
```

Then the Games menu (and the itch.io folder as a Games source, so downloaded
games are in *All games* too). The source needs Kodi stopped; check nothing
is playing first:

```bash
ssh root@192.168.1.3 '
  systemctl stop kodi
  python3 /storage/itch-games/games-menu.py --source
  systemctl start kodi
  sleep 40
  kodi-send --action="RunScript(script.skinvariables,action=buildtemplate,force)"
'
```

Optional: `script.module.qrcode` (Kodi's repository; TMDb Helper already
installs it) for Buy's QR code. Without it the page shows the address.

## Browser games

Kodi on LibreELEC draws straight to the screen, and nothing else can while it
runs, so a browser game takes the screen from Kodi and gives it back:

1. OK on a browser game asks first (*Kodi steps aside until it ends*), then
   the add-on starts its launcher ([`webplay.py`](../kodi-addons/plugin.program.itchio/resources/lib/webplay.py))
   with `systemd-run`, as the unit `livingroom-play`, which outlives Kodi.
2. The launcher stops Kodi and starts the **web player** container: cage (a
   screen for one app) and Chromium in kiosk mode at 1920x1080, with the GPU,
   the sound (the HDMI port the TV is on), every input device and udev. The
   game's itch.io player opens framed at the size it's made for, scaled to
   fill the TV.
3. **To come back:** **End the game** on the web remote (its usual address,
   see below), Home on a phone pad, **Select + Start** held 2 seconds on any
   controller, or **Back** on the TV remote. The TV turning off ends the
   game too, and so does a new emergency alert (the launcher runs Emergency
   Alerts' check every 5 minutes, since Kodi isn't there to).
4. Kodi always starts again, also when the browser crashes (the unit starts
   Kodi when it stops, whatever happened to the launcher). If the TV was
   turned off, Kodi's CEC *Devices to power on during startup* is set to none
   first so it doesn't wake the TV; the next browser game puts it back.

While Kodi is stopped the web remote, chat, Break Time and the TV's own
volume buttons (CEC through Kodi) aren't there. So the launcher answers on
the remote's address (port 8080, Kodi's web server) with a **stand-in page**
([`standin.py`](../kodi-addons/plugin.program.itchio/resources/lib/standin.py)):
the game that's on, with its cover, a big **End the game** button (tap it
twice, so a stray tap doesn't end someone's game) and a link to the
Gamepad. The remote's home-screen app opens it too; the remote's Gamepad
link goes to port 9095, and apps like Kore get an error saying a browser
game is on. When the game ends, the launcher lets go of the port before
Kodi starts, and the page waits for Kodi and opens the real remote.

The **phone pads** keep working: since version 1.2 they run in a service of
their own (`livingroom-pad`), which also serves the Gamepad page on port
9095 so phones can join during a game (`http://<TV>:9095/`).

**Set up once:** the Docker add-on
([part 05](../../docs/setup-guide/05-docker-pi5.md)), then the web player
image (Debian 13, Chromium, about 600 MB). The first browser game offers to
build it (10 to 20 minutes, in the background), or by hand, the same way
(as the unit `livingroom-web-build`, so it keeps going when the terminal
closes, and a browser game started meanwhile says it's still being set up):

```bash
ssh root@192.168.1.3 'systemd-run --unit=livingroom-web-build --collect --nice=10 \
  /storage/.kodi/addons/service.system.docker/bin/docker build --pull -t livingroom-web-player \
  /storage/.kodi/addons/plugin.program.itchio/resources/web-player'
ssh root@192.168.1.3 'journalctl -fu livingroom-web-build -o cat'     # follow it; done when it stops
```

After an add-on update that changes `resources/web-player/`, build it again
the same way.

Chromium's profile is kept in `/storage/itch-games/web-player/profile/`, so
games that save in the browser keep their saves.

**Controllers in the browser:** browsers give the standard layout only to
pads they know (Xbox-style X-input, the DualShock 4, the Switch Pro). The
web player has a tester: start it with `webplay.py play --url
http://127.0.0.1:8763/tester` and press buttons on each pad.

## Settings

`/storage/itch-games/itch-games.json` (from
[`itch-games.example.json`](itch-games.example.json)). Leave a setting out
to keep its default.

| Setting | Default | What |
|---|---|---|
| `feeds` | 10 feeds: Game Boy, Game Boy Color, GB Studio, GBA, NES, SNES, Genesis, Mega Drive, Master System, Game Gear | Browse feeds for homebrew: the part of `https://itch.io/games/…` before `.xml` |
| `pages` | `2` | Pages (about 36 games each) of every feed |
| `browser_feeds` | `input-gamepad/platform-web`, `made-with-pico-8`, `made-with-tic-80` | Feeds for browser games |
| `browser_pages` | `2` | Pages of those |
| `max_per_system` | `40` | Most homebrew games per system |
| `max_browser` | `60` | Most browser games |
| `paid` | `true` | Show paid games too (OK opens their page with Buy's QR code) |
| `library` | `true` | Read My library when there's an API key |
| `hide_adult` | `false` | Leave out games whose makers mark them adult (itch.io's 18+ warning). Off, they show marked **18+** |
| `exclude` | none | Game IDs or page addresses that never show |
| `exclude_tags` | none | Leave out games with any of these tags, e.g. `["Horror"]` |
| `max_requests` | `1200` | Most requests to itch.io in one run |

After editing: `systemctl start itch-games.service`.

## How the daily run behaves

- One request per game: its page has everything the TV shows (title,
  author, cover, screenshots, description, genre, tags, inputs, players,
  price, its files and its browser player). Pages are cached in
  `/storage/itch-games/cache/` and read again only when the feed says the
  game changed, or after 30 days. A daily run is a few dozen requests.
- Requests to itch.io are 2.5 seconds apart (images 0.3 s, the API 1 s).
  itch.io answered *429 Too Many Requests* once during the research, so a
  429 ends the run's fetching and the rest comes from the cache; a run also
  stops at `max_requests`. The next run carries on.
- A feed that can't be read uses its last copy. Without the API key, games
  that need it are left out until it's there.
- Artwork in `/storage/itch-games/art/`: the cover (at most 800 px), a 16:9
  tile for the rows and a 1920x1080 fanart from the first screenshot, both
  over a blurred copy of the picture, pixel art enlarged in whole steps so
  it stays crisp. About 250 kB a game. Pictures no game uses are deleted.
- Titles, makers' names and descriptions lose the characters the TV's font
  can't draw (Arctic Fuse 2's Inter has no Chinese, Japanese, Korean, Thai,
  Hebrew, Arabic or emoji, which show as boxes): *CastleEvil 古堡魅影 - Game
  Boy Advance* shows as *CastleEvil - Game Boy Advance*. A title with nothing
  left is made from the game's address (`…/castle-evil` → *Castle Evil*).
  The skin's *Default (Unicode)* font set would draw them, but it's another
  download and changes the font everywhere.
- A downloaded game stays on the TV (`/storage/emulators/itch.io/<system>/`,
  with its cover as `<name>.tbn`, which the Games screen shows) until it's
  removed, even if it leaves the feeds.

## Useful commands

```bash
journalctl -u itch-games.service -n 30 -o cat      # last run's output
systemctl start itch-games.service                 # rebuild now
journalctl -u livingroom-play -n 50 -o cat         # the last browser game: how it started and ended
python3 /storage/.kodi/addons/plugin.program.itchio/resources/lib/webplay.py stop       # end a browser game
python3 /storage/.kodi/addons/plugin.program.itchio/resources/lib/webplay.py restore    # Kodi's CEC wake setting back (Kodi stopped)
grep itchio /storage/.kodi/temp/kodi.log            # the add-on's messages
```

On a computer, `python3 build-itch-games.py --data ./test --limit 3` builds
a small catalog (3 games a feed) into `./test`.

## Not checked on the Pi yet

Written on 2026-12-09 while the Pi was off the network; the builder and the
pieces that don't need the TV were tested on a computer (against itch.io,
and against a stand-in for its API). Installed on the Pi the same evening
(the builder, its timer, the add-on, the rows and the Games source), then the
API key, the Docker add-on (12.2.0.4), the web player image (882 MB) and
gamepad 1.2. Checked there: the builder runs (a first quick run: 44 games in
4 minutes), the rows and the Browse tiles show on Games with their artwork,
and a Homebrew game downloads and plays. Still to check:

- [x] Downloads with the real key (2026-12-09): the API takes the key as
      it is (`Authorization: <key>`, no `Bearer`), and a free game's ROM
      downloads with the key alone (*Tobu Tobu Girl Deluxe*, 256 kB, a valid
      Game Boy header).
- [ ] A bought game downloads with its download key.
- [ ] `setGameClient` starts the right emulator without Kodi asking; the
      Games screen shows the `.tbn` covers.
- [ ] The web player image builds on the Pi; cage takes the screen after
      Kodi stops, picture and sound come out of the TV, the GPU is used.
- [ ] CEC: does the LG switch inputs when Kodi stops; does Back reach the
      launcher; does the TV turning off end the game; is Kodi's
      `wake_devices` setting where the launcher expects it.
- [ ] Each controller and a phone pad in the gamepad tester (standard
      layout or not); which 4 pads Chromium picks when more are on.
- [ ] The stand-in page on port 8080: End the game works, and Kodi's web
      server gets the port back afterwards (the stand-in's closed
      connections linger a minute; Kodi's server library normally reuses the
      port anyway).
- [ ] Performance: PICO-8, TIC-80, GB Studio, Phaser/Construct, Godot and
      Unity games; mark the ones that don't play well with `exclude`.
