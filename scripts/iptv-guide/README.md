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

## Useful commands

```bash
journalctl -u iptv-guide.service -n 20 -o cat   # last run's output
systemctl start iptv-guide.service              # rebuild now
systemctl list-timers iptv-guide.timer          # next scheduled run
```

To use a different country's list, change `ExecStart` in
`iptv-guide.service` to add `--playlist https://iptv-org.github.io/iptv/countries/<cc>.m3u`.
The guides are US-centric, so other countries will match far fewer channels.
