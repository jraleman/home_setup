# IPTV guide builder

Gives the free iptv-org playlist a TV guide (EPG) in IPTV Simple Client.

The iptv-org playlist has no guide, and its channel IDs don't match any free
guide. `build-guide.py` downloads the playlist and four free XMLTV guides
(Pluto TV, Samsung TV Plus, Roku, EPGTalk). It matches channels (Pluto TV
exactly, by the channel ID in the stream URL; the rest by name) and writes:

| File | What |
|---|---|
| `/storage/iptv/playlist.m3u` | The playlist, with `tvg-id`s that point at the guide |
| `/storage/iptv/guide.xml.gz` | One guide, with only the channels that matched |

On the US list, about **470 of ~1,500 channels (31%)** get a guide. The
rest are mostly small local stations with no free guide anywhere. Name
matching can occasionally pick the wrong station when several channels share
a name (e.g. local CBS affiliates).

It only uses the Python standard library, so it runs on LibreELEC unchanged.
If a guide fails to download it's skipped. If everything fails, the previous
files are kept.

## Install on the Pi

From this folder on your computer:

```bash
scp build-guide.py iptv-guide.service iptv-guide.timer root@192.168.1.3:/storage/
ssh root@192.168.1.3 '
  mkdir -p /storage/iptv /storage/.config/system.d
  mv /storage/build-guide.py /storage/iptv/
  mv /storage/iptv-guide.service /storage/iptv-guide.timer /storage/.config/system.d/
  systemctl daemon-reload
  systemctl start iptv-guide.service       # first run, about 1 minute
  systemctl enable --now iptv-guide.timer  # then daily at 04:30
'
```

Then in Kodi: *Settings → Add-ons → My add-ons → PVR clients → PVR IPTV
Simple Client → Configure*:

| Tab | Setting | Value |
|---|---|---|
| General | Location | Local path (include local network) |
| General | M3U playlist path | `/storage/iptv/playlist.m3u` |
| General | Refresh mode / hour | Once per day / 5 |
| EPG | Location | Local path (include local network) |
| EPG | XMLTV path | `/storage/iptv/guide.xml.gz` |

Restart Kodi afterwards (*Power → Reboot*), or the add-on keeps using
its old settings.

## All of Pluto TV (`--pluto-all`)

The iptv-org list has about 200 of Pluto TV's ~470 US channels. With
`--pluto-all` (set in `iptv-guide.service`), each rebuild also:

- adds every Pluto channel the list is missing, with Pluto's official
  stream, logo and guide, in a group named after Pluto's own category
  (*Reality*, *Competition Reality*, *True Crime*, *Classic TV*, *Westerns*,
  *Sci-Fi*, *En Español*…);
- repairs iptv-org entries that point at a Pluto channel ID Pluto no longer
  uses (their streams fail), by switching them to the current ID with the
  same name, and renames entries whose ID now belongs to a different
  channel to Pluto's current name (e.g. *Pluto TV Pride*, listed by iptv-org
  as "Pluto TV Reality"). Kodi sees a repaired or renamed channel as a new
  one.

Pluto's lineup comes from its public channel list (`api.pluto.tv`). Pluto is
free and official, and US-only: outside the US most of it won't play.

## Favourite channel groups (optional)

To get groups like **★ Sports** and **★ Entertainment** (the rows of the
**My Channels** tab), list your favourite channels in
`/storage/iptv/favourites.json` (start from
[`favourites.example.json`](favourites.example.json)). Each rebuild then:

- adds each listed channel to an extra group named after its category (with
  the `prefix`, `★ ` by default), on top of its usual group;
- moves the listed channels to the top of the playlist, in the file's order,
  so they're channels 1, 2, 3… and appear in that order within each group.

Channel names must match the playlist (e.g. `Fox Sports 1 (720p)`). Small
differences like a changed `(720p)` tag still match. Names that don't match
are reported in the log.

A favourite can also be a channel **the iptv-org list doesn't have**. Free
services like Pluto TV carry hundreds more channels, including 24/7 shows
(*Law & Order*, *Property Brothers*, Food Network's channels). Add those as
an object instead of a name:

```json
{"name": "Law & Order", "pluto": "68758038552299d2b08162e3"}
{"name": "Some channel", "url": "https://example.com/live/index.m3u8"}
```

`pluto` takes the Pluto TV channel ID. The builder adds the channel with
Pluto's official stream and its guide data. With `--pluto-all` every Pluto
channel is already in the playlist, so you can list it by name instead
(e.g. `"Ink Master"`). To find IDs, search the channel
names in Pluto's guide, e.g.
`curl -s https://i.mjh.nz/PlutoTV/us.xml.gz | zcat | grep -B1 -i "law & order"`:
the ID is the `<channel id="…">` above the name. Pluto's channels are free,
official and US-only. Some other services' channels (e.g. the Roku Channel's
NBC and National Geographic ones) are protected and won't play. The channels' names and stream URLs don't change, so
Kodi keeps them as the same channels: favourites and history still work.

After editing the file:

```bash
systemctl start iptv-guide.service   # rebuild now
systemctl restart kodi               # or wait for the daily 05:00 refresh
```

Each group can be a row in Arctic Fuse 2, as on the **My Channels** tab
([02 · Step 10](../../docs/02-pi5-libreelec.md#the-my-channels-tab)). Its
widget path is `pvr://channels/tv/%E2%98%85%20Sports@1/` (the group name
URL-encoded, `@1` for the first IPTV Simple configuration).

A channel that stops working (FX and HGTV's unofficial streams did) is best
removed from the file: it leaves the group, and the remaining favourites move
up.

To show a channel under a shorter name ("FX" instead of "FX (United States)
(720p)"), rename it in Kodi: *Settings → PVR & Live TV → General → **Channel
manager*** → the channel → **Channel name**. Don't change names in the
playlist itself: Kodi identifies channels by name and URL, so a renamed
channel would turn into a new one.

## Useful commands

```bash
journalctl -u iptv-guide.service -n 20 -o cat   # last run's output
systemctl start iptv-guide.service              # rebuild now
systemctl list-timers iptv-guide.timer          # next scheduled run
```

To use a different country's list, change `ExecStart` in
`iptv-guide.service` to add `--playlist https://iptv-org.github.io/iptv/countries/<cc>.m3u`.
The guides are US-centric, so other countries will match far fewer channels.
