# Seasonal row

A row on **Home**, between *Continue watching* and *Entertainment*, that is
only there during a season. The phone remote's *Live TV* page shows it too,
in the same place (except Panamá's, which is its own row there already):

| Season | When | Row | What's in it |
|---|---|---|---|
| **Christmas** | 1–26 December | *Christmas* | Pluto TV's Christmas movies (Holiday Cheer, Holiday Kids Movies, Películas de navidad, holiday romances) and specials (Ed Sullivan, The Nutcracker, Bocelli…), the categories taking turns |
| **Halloween** | 1–31 October | *Halloween* | Pluto TV's Halloween list, in Pluto's order (Sleepy Hollow, Scream, Pet Sematary…). No family filter. If Pluto has no Halloween category that year: haunted houses, supernatural horror, creature features |
| **Panamá** | 1–10 November (Fiestas Patrias: 3, 4, 5 and 10 November) | *Fiestas Patrias* | The **Panamá** live channels (TVN, Telemetro… with the desfiles), the same group as the Panamá row further down |
| **Easter** | Palm Sunday to Easter Monday | *Easter* | Pluto TV's Faith Based Films, those about Jesus and the Bible first (the Gospels, The Greatest Story Ever Told, The Ten Commandments…) |
| **Chinese New Year** | A week before to the Lantern Festival (day 15) | *Chinese New Year* | CCTV's **Spring Festival Gala** from its official YouTube channel ([@CCTVGala](https://www.youtube.com/@CCTVGala)), then Chinese films from Pluto TV: wuxia, Hong Kong action, Ip Man, Tai Chi Master… |

The rest of the year there's no row: Arctic Fuse 2 would show a *No Results*
card in an empty one.

**The Gala:** live on New Year's Eve when CCTV streams it, then the whole
show in four parts (CCTV uploads it as "《2027年春节联欢晚会》1/4"…) and the
English *Highlights*. Before this year's is on YouTube, the row has last
year's. It's in Mandarin. It plays through Grayjay, like the Live TV
channels from YouTube.

**Titles:** Pluto TV movies play through
[`plugin.video.plutovod`](../kodi-addons/plugin.video.plutovod/) (installed
with the [free movies](../free-movies/README.md)), with Pluto's ads, so the
Ad Break Badge and Break Time work as usual. A show opens as a folder of its
episodes. Up to 40 titles, 12 of them shows.

## How it works

Two parts:

- [`build-seasonal.py`](build-seasonal.py), daily at 05:00 (`seasonal.timer`):
  works out today's season, picks its titles (Pluto TV's catalogue, YouTube
  for the Gala) and writes them to
  `/storage/.kodi/userdata/addon_data/plugin.video.seasonal/row.json`. Then
  it puts the row on Home in the skin's menu file, or takes it off.
- [`plugin.video.seasonal`](../kodi-addons/plugin.video.seasonal/) lists
  `row.json` as the row. Its small service, inside Kodi, reloads the row
  when the file changes, so new titles show without anything else happening
  on the TV, and rebuilds the menu when the builder asks it to.

**The skin blinks twice a season.** Adding or removing a row means
rebuilding Arctic Fuse 2's menu and reloading the skin. That's only on a
season's first day and the day after its last:

1. At 05:00 the builder changes the menu file and leaves a `rebuild` file
   next to `row.json`.
2. The add-on's service (inside Kodi, checking every 10 seconds) rebuilds
   the menu without reloading the skin, once nothing is playing: about 20
   seconds of work, nothing on screen.
3. The skin reloads (a blink, and the side menu goes back to Home) the
   first time Kodi is on Home with no screensaver, no dialog and nothing
   playing: usually a few seconds after someone turns the TV on. If Kodi
   restarts first, there's nothing left to reload.

Why it's done this way (tried on 2026-12-11):

- **Not from outside Kodi.** Every way in ends the screensaver, and with
  Kodi's CEC setting *wake devices when the screensaver ends* on, that turns
  the TV on: `kodi-send`, and JSON-RPC's `Addons.ExecuteAddon` too (it opens
  script.skinvariables as a video plugin).
- **Not under the screensaver.** Reloading the skin while the Kaster
  screensaver (a Python window) was on crashed Kodi a minute later, and
  Kodi's restart turned the TV on.

If Pluto can't be reached on a season's first day, the row isn't added that
day (it would be empty). On later days the last list stays.

## Install on the Pi

From the `scripts` folder on your computer:

```bash
scp seasonal/build-seasonal.py seasonal/seasonal.example.json \
    seasonal/seasonal.service seasonal/seasonal.timer root@192.168.1.3:/storage/
scp -r kodi-addons/plugin.video.seasonal root@192.168.1.3:/storage/.kodi/addons/
ssh root@192.168.1.3 '
  mkdir -p /storage/seasonal /storage/.config/system.d
  mv /storage/build-seasonal.py /storage/seasonal/
  mv /storage/seasonal.example.json /storage/seasonal/seasonal.json
  mv /storage/seasonal.service /storage/seasonal.timer /storage/.config/system.d/
  systemctl daemon-reload
  kodi-send --action=UpdateLocalAddons
'
curl -s -H 'Content-Type: application/json' http://192.168.1.3:8080/jsonrpc \
  -d '{"jsonrpc":"2.0","id":1,"method":"Addons.SetAddonEnabled","params":{"addonid":"plugin.video.seasonal","enabled":true}}'
ssh root@192.168.1.3 'systemctl enable --now seasonal.timer && systemctl start seasonal.service'
```

`kodi-send` ends the screensaver: with the TV off, run it while the
screensaver isn't on (or expect the TV to turn on).

The first run adds the row if a season is on (the skin blinks the next time
someone's on Home), or does nothing. Needs the free movies' `plugin.video.plutovod`, and Grayjay
for the Gala.

## Settings

`/storage/seasonal/seasonal.json` (from
[`seasonal.example.json`](seasonal.example.json)). Leave a setting out to
keep its default.

| Setting | Default | What |
|---|---|---|
| `max` | `40` | Most titles in the row |
| `max_series` | `12` | Most shows (each is a folder of episodes) |
| `chinese_new_year` | — | First days of Chinese New Year after 2040, e.g. `{"2041": "02-01"}`. 2026–2040 are built in |
| `seasons` | the five above | The whole list, replacing the built-in one: copy `DEFAULTS["seasons"]` from the script and change it |

A season has an `id`, a `label` (the row's title), `dates`, and either
`pluto` or `group`:

| Key | What |
|---|---|
| `dates` | `{"from": "12-01", "to": "12-26"}`, `{"easter": [-7, 1]}` (days from Easter Sunday) or `{"chinese_new_year": [-7, 14]}` |
| `pluto` | Pluto TV categories, as patterns on the category name (`"holiday kids"`, `"faith"`), taking turns in the row |
| `only` | Keep only titles whose name or description matches (Christmas: *christmas, santa, navidad…*) |
| `only_from` | The same, for one of the `pluto` patterns only (Chinese films from World Cinema) |
| `first` | Titles that match go first (Easter: *jesus, gospel, bible…*) |
| `fallback` | Categories to use when `pluto` finds fewer than 10 titles |
| `gala` | `true`: CCTV's Spring Festival Gala at the front |
| `group` | `{"path": "pvr://channels/tv/Panam%C3%A1@2/", "target": "tvguide"}`: a Live TV channel group as the row |

## Useful commands

```bash
journalctl -u seasonal.service -n 20 -o cat              # last run's output
python3 /storage/seasonal/build-seasonal.py --dry-run    # today's row, changing nothing
python3 /storage/seasonal/build-seasonal.py --dry-run --date 2027-02-06   # another day's
systemctl start seasonal.service                          # run now
```

- **The row stays after a season ended:** look in
  `/storage/.kodi/userdata/addon_data/plugin.video.seasonal/`. A `rebuild`
  file means the rebuild is waiting for playback to stop; a `reload` file
  means it's rebuilt and the skin reloads the next time Kodi is idle on Home.
  Neither, and the Seasonal add-on may be disabled.
- **A title won't play** ("Pluto TV couldn't be reached"): see the
  [free movies' notes](../free-movies/README.md#useful-commands).
- **To take the row away for good:** `systemctl disable --now seasonal.timer`,
  then delete the row with *Skin settings → Customise shortcuts → Widgets*
  (or restore `skinvariables-shortcut-sidemenu.json.bak-seasonal`, the menu
  from before the first run).
