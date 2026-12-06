# Radio: the Music section

Free internet radio by genre, as Kodi **radio channels**, plus Panamanian
plena mixes from YouTube. Together they make the **Music** item of the side
menu ([02 · Set up the home menu](../../docs/setup-guide/02-pi5-libreelec.md#set-up-the-home-menu)):

| Row | What | Stations |
|---|---|---|
| **Chill & Vibes** | Downtempo, lo-fi, ambient, lounge | SomaFM Groove Salad, Lofi 24/7, Smooth Chill, Ambient Modern, Sensual Lounge Radio |
| **EDM** | House, trance, dance, bass | Intense Radio, Dance Wave!, Los 40 Dance, ElectroDanceWorld, UK Bass Radio |
| **IDM** | Intelligent dance music, braindance, glitch | SomaFM cliqhop idm, Boards of Canada 24/7, Sprawl FM Code, dinamo.fm smog, 16Bit.FM I.D.E.A. |
| **Jazz (Bebop)** | Bebop and hard bop | KJazz Bebop Channel, Ella Radio Bebop, Radio Caprice Hard Bop, 181.FM BeBop Jazz, Jazz24 |
| **Prog Rock** | Progressive rock | Radio Caprice Progressive Rock, Progressive Rock AZUSA, The Prog Rock Machine, Exclusively Genesis, Exclusively Pink Floyd |
| **Punk & Hardcore** | Punk, post-hardcore | Radio Caprice Punk & Post-Hardcore, Big R 80s Punk Rock, Rock The World Punk Rock, Punk Rock Demonstration |
| **Latino** | Salsa, cumbia, reggaetón, urbano | Radio Panamericana, Olímpica Stereo Medellín, Latina Reggaeton, Loca FM Urban, Cumbia Total, Z 92 Miami |
| **Panamá Radio** | Panamanian stations with urbano and plena | NSR Live, Wakala Radio, Original Stereo 90.7, La Mega, TropiQ |
| **Plena mixes** | Panamanian DJs' newest plena mix on YouTube | Dj Nova 507, DJ Tule, Dj Pritty, DJ XHEBY, Dj Chelino, DJ Andrisito, DJ Edwin PTY |
| **Browse** | *All stations*: Kodi's Radio screen | |

- **Ads:** SomaFM, KJazz HD2 and Radio Caprice are listener-supported, with
  no ads. Commercial stations (Los 40, Z 92 and others) play radio ads; the
  [Ad Break Badge](../kodi-addons/README.md#ad-break-badge) can't see those
  (radio streams don't mark them). laut.fm stations were left out for their
  ads.
- **Plena:** no station plays only plena, so the **Panamá Radio** stations
  play it mixed with reggaetón and other urbano, and the **Plena mixes** row
  has the real thing: each DJ is a channel that plays their newest upload with
  "plena" in the title (a video, with a seek bar). They're the **Plena** group
  of the YouTube channels in Live TV
  ([`scripts/grayjay/`](../grayjay/README.md#broadcasters-live-streams-eg-panamá)).

## How it works

| File | Runs on | What |
|---|---|---|
| `stations.json` | | The stations by genre, each by its [Radio Browser](https://www.radio-browser.info/) ID |
| `build-radio.py` + `radio.service` / `.timer` | the Pi, daily at 04:45 | Checks each station and writes `/storage/iptv/radio.m3u` |
| `instance-settings.xml` | | A third IPTV Simple Client instance, **Radio**, that reads that playlist |
| `music-menu.py` | the Pi, once | Adds the Music item to the side menu |
| `radio.json` (written by `build-radio.py --web`) | the Pi, daily | The stations' stream addresses for the web remote's *Play on: This phone* |
| `make-logos.py` + `logos/` | your computer | Stand-in logos for stations whose own logo is missing or broken |

`build-radio.py` asks Radio Browser for each station's current stream address
(stations move their streams; the ID stays), checks that it sends audio,
and writes it to the playlist with `radio="true"` and the genre as its
group. Kodi lists them under **Radio**, one channel group per genre, numbered
from 9001. A station that stops answering keeps its place for 3 days with its
last working address, then drops out until it comes back. If no station plays
at all (the network is down), the previous playlist stays. Standard library
only, so it runs on LibreELEC unchanged. A station whose logo in Radio
Browser is missing or doesn't load (some servers refuse Kodi) gets one from
`logos/`: its name on the house navy.

The Radio instance re-reads the playlist every hour, so daily changes show
without a restart.

The service also writes the stations' addresses to
`/storage/.kodi/addons/webinterface.livingroom/radio.json` (`--web`), next to
the [web remote](../kodi-addons/README.md#living-room-tv-web-remote): its
**Music** view can play a station on the phone itself, and Kodi doesn't give
out a channel's stream address. A playlist address (`.pls`, `.m3u`) is
swapped for the stream in it, since browsers only play the stream. Each
station also says whether its stream lets a web page read the sound
(`"cors"`), for the web remote's bars.

On the TV, a station plays over a music visualizer; see
[Visualizer Shuffle](../kodi-addons/README.md#visualizer-shuffle).

## Install on the Pi

From this folder on your computer:

```bash
scp build-radio.py music-menu.py root@192.168.1.3:/storage/iptv/
scp stations.json root@192.168.1.3:/storage/iptv/radio-stations.json
scp -r logos root@192.168.1.3:/storage/iptv/radio-logos
scp radio.service radio.timer root@192.168.1.3:/storage/.config/system.d/
scp instance-settings.xml root@192.168.1.3:/storage/.kodi/userdata/addon_data/pvr.iptvsimple/instance-settings-3.xml
ssh root@192.168.1.3 '
  systemctl daemon-reload
  systemctl start radio.service          # first run, about 10 seconds
  systemctl enable --now radio.timer     # then daily at 04:45
  python3 /storage/iptv/music-menu.py    # the Music item
'
```

The instance file only takes effect when Kodi starts, so restart Kodi
(*Power → Reboot*, or the web remote's restart). The new instance is
`instance-settings-3.xml` because Live TV and YouTube already use 1 and 2:
pick the next free number if yours differ. `music-menu.py` assumes Kodi gives
it PVR client ID 3 (check with JSON-RPC `PVR.GetClients`; otherwise run it
with `--client N`). After the restart, apply the menu:

```bash
ssh root@192.168.1.3 'kodi-send --action="RunScript(script.skinvariables,action=buildtemplate,force)"'
```

For the Plena mixes, add the **Plena** group from
[`youtube-channels.example.json`](../grayjay/youtube-channels.example.json)
to `/storage/iptv/youtube-channels.json` and run
`systemctl start youtube-guide.service`; the YouTube instance picks it up
within 15 minutes. The **Browse** tile needs Browse Tile 1.1
([`scripts/kodi-addons/`](../kodi-addons/README.md#browse-tile)).

## Change the stations

Find a station on [radio-browser.info](https://www.radio-browser.info/)
(its page's address ends in the ID), add it to `stations.json` as
`{"name": "<name on the TV>", "uuid": "<ID>"}`, and copy the file to the Pi
as `/storage/iptv/radio-stations.json`. Then:

```bash
python3 make-logos.py                      # stand-in logo for the new station
scp -r logos/. root@192.168.1.3:/storage/iptv/radio-logos/
ssh root@192.168.1.3 'systemctl start radio.service'
```

A new **genre** is a new group in `stations.json`; run
`python3 /storage/iptv/music-menu.py` and the `buildtemplate,force` line
above to add its row.

On a computer, `python3 build-radio.py --out radio.m3u` builds the playlist
here, to see which stations play.
