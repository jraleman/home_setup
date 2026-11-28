# Grayjay: app sync and YouTube in Live TV

Two helpers for the grayjay-kodi add-on
([03 · C4](../../docs/03-media-sources.md#c4-grayjay-youtube-and-more-without-api-keys-experimental)):

| File | Runs on | What |
|---|---|---|
| `pair-grayjay.sh` | your computer | Pairs the TV with the Grayjay app and copies the app's subscriptions to the TV |
| `build-youtube-guide.py` + `youtube-guide.service` / `.timer` | the Pi, hourly | Turns those subscriptions into a **YouTube** channel group in Live TV |

Grayjay has no accounts. Your subscriptions live in the app on each device,
and devices exchange them directly over your home network. The Kodi add-on
also can't sign in to YouTube, so its YouTube home page is generic "Top
Stories". Subscriptions are what make it yours.

## Pair with the Grayjay app

Needs: the Grayjay app on a phone or computer on the same network as the TV,
SSH key access to the Pi ([02 · Step 4](../../docs/02-pi5-libreelec.md)), and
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
  re-reads them every 60 minutes. The timer rebuilds them every hour.

Needs: grayjay-kodi installed with all three patches, and IPTV Simple Client
([03 · D1](../../docs/03-media-sources.md#d1-install-and-add-a-playlist)).

### Install on the Pi

From this folder on your computer:

```bash
scp build-youtube-guide.py youtube-guide.service youtube-guide.timer root@192.168.1.3:/storage/
ssh root@192.168.1.3 '
  mkdir -p /storage/iptv /storage/.config/system.d
  mv /storage/build-youtube-guide.py /storage/iptv/
  mv /storage/youtube-guide.service /storage/youtube-guide.timer /storage/.config/system.d/
  systemctl daemon-reload
  systemctl start youtube-guide.service        # first run, a few seconds
  systemctl enable --now youtube-guide.timer   # then hourly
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
| General | Refresh mode / interval | Repeated refresh / 60 |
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
    <setting id="m3uRefreshIntervalMins">60</setting>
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

New subscriptions show up in Live TV after the next rebuild plus IPTV Simple's
next re-read, so up to two hours. Restarting Kodi after a rebuild is
immediate.
