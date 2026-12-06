# Grayjay: app sync and YouTube in Live TV

Two helpers for the grayjay-kodi add-on
([03 · C4](../../docs/setup-guide/03-media-sources.md#c4-grayjay-youtube-and-more-without-api-keys-experimental)):

| File | Runs on | What |
|---|---|---|
| `pair-grayjay.sh` | your computer | Pairs the TV with the Grayjay app and copies the app's subscriptions to the TV |
| `build-youtube-guide.py` + `youtube-guide.service` / `.timer` | the Pi, every 15 min | Turns those subscriptions into a **YouTube** channel group in Live TV, plus broadcasters' YouTube live streams (e.g. a **Panamá** group) |

Grayjay has no accounts. Your subscriptions live in the app on each device,
and devices exchange them directly over your home network. The Kodi add-on
also can't sign in to YouTube, so its YouTube home page is generic "Top
Stories". Subscriptions are what make it yours.

## Pair with the Grayjay app

Needs: the Grayjay app on a phone or computer on the same network as the TV,
SSH key access to the Pi ([02 · Step 4](../../docs/setup-guide/02-pi5-libreelec.md)), and
`qrencode` on your computer for the QR code (`sudo pacman -S qrencode`,
`sudo apt install qrencode`, or `brew install qrencode`).

```bash
scripts/grayjay/pair-grayjay.sh 192.168.1.3
```

The script:

1. turns on *Sync* in the add-on (and restarts its background service);
2. gets the add-on's pairing link and shows it as a **QR code on the TV** and
   in the terminal;
3. waits for the app: in Grayjay open *Settings → Sync*, turn sync on, add a
   device and **scan the QR code**;
4. once paired, reports how many subscriptions arrived and rebuilds the
   YouTube channels in Live TV.

The TV stays paired. To copy new subscriptions later, open *YouTube
(Grayjay) → [ Sync ] → Sync now with all* on the TV, or run the script again.

> **Experimental.** grayjay-kodi implements only part of Grayjay's sync
> protocol (subscriptions and groups, LAN only, no relay). If pairing works
> but no subscriptions arrive, subscribe on the TV instead: open a video's
> context menu → the channel → **[ Subscribe ]**.

## YouTube channels in Live TV

Every YouTube channel you follow becomes a TV channel in a **YouTube** group.
The guide shows its newest upload (title, description, thumbnail) as what's
on now. Selecting the channel plays that video as a normal video, with a seek
bar, resume points and watch history. Shorts are left out.

How it works:

- `build-youtube-guide.py` reads Grayjay's `subscriptions.json` and gets each
  channel's newest upload from YouTube's public RSS feeds (no API key). It
  writes `/storage/iptv/youtube.m3u`, `/storage/iptv/youtube-guide.xml`, and
  `latest.json` in the add-on's data folder.
- Each channel's stream is
  `plugin://plugin.video.grayjay/?action=play_latest&…`, an action added by
  [`grayjay-kodi-03-play-latest.patch`](../patches/grayjay-kodi-03-play-latest.patch).
  The URL never changes, so Kodi keeps the channel's number, favourites and
  history while the video behind it changes.
- A second IPTV Simple Client playlist ("instance") reads the two files and
  re-reads them every 15 minutes. The timer rebuilds them every 15 minutes.

### Broadcasters' live streams (e.g. Panamá)

Many TV stations stream their newscasts, matches and events live on their
own YouTube channels. List those channels in `/storage/iptv/youtube-channels.json`
(start from [`youtube-channels.example.json`](youtube-channels.example.json),
which has Telemetro, RPC Deportes, TVN, TVN Noticias, TVMax, ECO TV and SERTV,
plus a **Cartoons** group of 14 show channels, from Bluey to Dexter's Lab,
and a **Plena** group of 7 Panamanian DJs, each following their newest plena
mix, for the Music section ([`scripts/radio/`](../radio/README.md)))
and each becomes a channel in its own group:

- **Live now:** the guide shows "🔴 EN VIVO: …" and the channel plays the
  live stream. The add-on also checks when you press play, so a stream that
  started after the last rebuild still plays live.
- **Not live:** it plays the most recent broadcast (past streams count).

These are the stations' official YouTube channels, so nothing is
location-blocked or unofficial. A channel is only as "live" as its YouTube
schedule: most stream newscasts and events, not 24/7.

Don't use emoji such as flags in group names: Kodi misreads the playlist's
text encoding and shows the name garbled. `★` and accents are fine.

Options in `youtube-channels.json`:

| Key | Where | What |
|---|---|---|
| `match` | channel | Follow the live stream whose title contains this text, for YouTube channels running several at once. E.g. `"match": "Phineas"` on `@disneychannelanimation` makes a *Phineas and Ferb TV*. When none is live, it plays the newest upload with that text in its title. If none of the channel's 15 newest uploads has it (e.g. `"match": "Smiling Friends"` on `@adultswim`), it plays the top result for that text from the channel's own search. |
| `logo` | channel | Logo URL. Default: the YouTube channel's avatar, or for `match` channels a thumbnail of the show. |
| `live_label` | group | Label in the guide when live: `🔴 EN VIVO: …` by default, e.g. `"LIVE"` for English channels. |

**Live streams play through the official YouTube add-on** when it's installed
and enabled (no API keys needed for this). Some live streams, Disney's
marathons among them, don't open through Grayjay. Grayjay is still used for
everything else, and for live streams when the YouTube add-on isn't there.

Needs: grayjay-kodi installed with all four patches, and IPTV Simple Client
([03 · D1](../../docs/setup-guide/03-media-sources.md#d1-install-and-add-a-playlist)).

### Install on the Pi

From this folder on your computer:

```bash
scp build-youtube-guide.py youtube-guide.service youtube-guide.timer youtube-channels.example.json root@192.168.1.3:/storage/
ssh root@192.168.1.3 '
  mkdir -p /storage/iptv /storage/.config/system.d
  mv /storage/build-youtube-guide.py /storage/iptv/
  mv /storage/youtube-channels.example.json /storage/iptv/youtube-channels.json   # optional
  mv /storage/youtube-guide.service /storage/youtube-guide.timer /storage/.config/system.d/
  systemctl daemon-reload
  systemctl start youtube-guide.service        # first run, a few seconds
  systemctl enable --now youtube-guide.timer   # then every 15 minutes
'
```

Then add the second IPTV Simple Client playlist. In Kodi: *Settings →
Add-ons → My add-ons → PVR clients → PVR IPTV Simple Client → Configure →
**Add add-on configuration***:

| Tab | Setting | Value |
|---|---|---|
| General | Instance name | `YouTube (Grayjay)` |
| General | Location | Local path (include local network) |
| General | M3U playlist path | `/storage/iptv/youtube.m3u` |
| General | Cache M3U at local storage | Off |
| General | Refresh mode / interval | Repeated refresh / 15 |
| EPG | Location | Local path (include local network) |
| EPG | XMLTV path | `/storage/iptv/youtube-guide.xml` |
| EPG | Cache XMLTV at local storage | Off |

Restart Kodi (*Power → Reboot*). The channels are under *TV → Channels*, in
the **YouTube** group (side menu: press **Left**).

Or over SSH, which writes the same settings and restarts Kodi:

```bash
ssh root@192.168.1.3 '
  cat > /storage/.kodi/userdata/addon_data/pvr.iptvsimple/instance-settings-2.xml <<EOF
<settings version="2">
    <setting id="kodi_addon_instance_name">YouTube (Grayjay)</setting>
    <setting id="kodi_addon_instance_enabled">true</setting>
    <setting id="m3uPathType">0</setting>
    <setting id="m3uPath">/storage/iptv/youtube.m3u</setting>
    <setting id="m3uCache">false</setting>
    <setting id="m3uRefreshMode">1</setting>
    <setting id="m3uRefreshIntervalMins">15</setting>
    <setting id="epgPathType">0</setting>
    <setting id="epgPath">/storage/iptv/youtube-guide.xml</setting>
    <setting id="epgCache">false</setting>
</settings>
EOF
  systemctl restart kodi'
```

(Check first that `instance-settings-2.xml` doesn't exist. If it does, use the
next free number.)

## Useful commands

```bash
journalctl -u youtube-guide.service -n 20 -o cat   # last run's output
systemctl start youtube-guide.service              # rebuild now
systemctl list-timers youtube-guide.timer          # next scheduled run
```

New subscriptions and channels show up in Live TV within about 30 minutes
(the next rebuild plus IPTV Simple's next re-read). Restarting Kodi after a
rebuild is immediate.
