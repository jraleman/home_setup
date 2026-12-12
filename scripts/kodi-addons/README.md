# Kodi add-ons for this setup

Small add-ons written for this setup; they aren't in any Kodi repository.
Two make the first rows of the Home tab
([02 · The Home tab](../../docs/setup-guide/02-pi5-libreelec.md#the-home-tab)); the third (the
older Weather Tile) is the weather alone, the fourth is the web remote for
phones and computers
([02 · Phones and computers](../../docs/setup-guide/02-pi5-libreelec.md#phones-and-computers)),
the fifth gives that remote its TV power button, the sixth plays the
Pluto TV movies in the Movies library
([`scripts/free-movies/`](../free-movies/README.md)), and the seventh makes
the **Browse** row on Live TV, Games and Movies
([02 · OK moves into the rows](../../docs/setup-guide/02-pi5-libreelec.md#ok-moves-into-the-rows)).
The eighth pops up emergency warnings (tornadoes, earthquakes and the like)
and nothing else, the ninth shows the web remote's *Full screen* messages,
and the tenth plays its links from Instagram, TikTok, Twitch and the like.
The next two are the house's [chat](#chat): the remote's Chat tab (and a
page of its own for guests), and the add-on on the TV that keeps the
messages and shows them under *Options*.
The [Ad Break Badge](#ad-break-badge) puts a yellow **AD** on what's
playing while it's an ad, [Break Time](#break-time) covers those ads with
a quiz, memes and "on this day", and [Visualizer Shuffle](#visualizer-shuffle)
picks what the TV shows while a radio station plays. [itch.io](#itchio) puts
indie games for old consoles on the Games menu, and [Seasonal](#seasonal)
lists the season's row on Home (Christmas, Halloween…).

| Add-on | Row | What it does |
|---|---|---|
| [`plugin.program.summary`](plugin.program.summary/) | **Summary** (style *Banner*) | The weather and this week near Tempe in one tile; OK shows the week as text |
| [`plugin.video.continuewatching`](plugin.video.continuewatching/) | **Continue watching** (style *Landscape*) | Recently watched channels and unfinished videos, newest first |
| [`plugin.program.weathertile`](plugin.program.weathertile/) | *(not used on Home now)* | The weather alone, as one banner tile |
| [`webinterface.livingroom`](webinterface.livingroom/) | *(web interface)* | The phone-first remote at `http://<TV>:8080` |
| [`script.livingroom.power`](script.livingroom.power/) | *(none; a small background service)* | Turns the TV on or off over HDMI-CEC, for the web remote's power button, and presses the TV's own volume keys for its volume buttons. Turning it off, from the web remote or the TV's own remote, stops what's playing and leaves Kodi on Home |
| [`script.livingroom.message`](script.livingroom.message/) | *(none)* | Shows a message in the middle of the TV until OK is pressed, for the web remote's *Full screen* messages |
| [`plugin.video.livingroom.link`](plugin.video.livingroom.link/) | *(none)* | Plays links from Instagram, TikTok, Twitch, Kick, X, Facebook, Vimeo, Dailymotion and more (yt-dlp), for the web remote's *Play a link*: see [Play Link](#play-link) |
| [`plugin.program.browsetile`](plugin.program.browsetile/) | **Browse** (style *Banner*), last row of Live TV, Games, Movies and Music | One tile that opens the item's full screen: TV guide, All games, All movies, All stations; on Games also an **itch.io** tile |
| [`plugin.video.plutovod`](plugin.video.plutovod/) | *(none)* | Plays the Pluto TV movies in the Movies library: gets a fresh Pluto stream link at play time. Installed with the [free-movies builder](../free-movies/README.md#install-on-the-pi) |
| [`service.livingroom.alerts`](service.livingroom.alerts/) | *(none, runs in the background)* | Official emergency warnings only, as a notification in the corner: see [Emergency Alerts](#emergency-alerts) |
| [`webinterface.livingroom.chat`](webinterface.livingroom.chat/) | *(web interface)* | The chat: the web remote's **Chat** tab, and a page of its own for guests at `http://<TV>:8080/addons/webinterface.livingroom.chat/`: see [Chat](#chat) |
| [`script.livingroom.chat`](script.livingroom.chat/) | *(Options → Chat)* | Keeps the chat's last 100 messages (a background service) and shows them in a panel on the TV: see [Chat](#chat) |
| [`webinterface.livingroom.pad`](webinterface.livingroom.pad/) | *(web interface)* | A phone as a game controller, always held sideways, at `http://<TV>:8080/addons/webinterface.livingroom.pad/`: see [Gamepad](#gamepad) |
| [`service.livingroom.gamepad`](service.livingroom.gamepad/) | *(none, runs in the background)* | Makes each phone on the Gamepad page a controller of its own on the TV, for up to 4 players: see [Gamepad](#gamepad) |
| [`plugin.program.itchio`](plugin.program.itchio/) | **Homebrew** (style *Landscape*) on Games | itch.io games for old consoles, downloaded and played by RetroPlayer, with your own library: see [itch.io](#itchio) |
| [`plugin.video.seasonal`](plugin.video.seasonal/) | **Christmas**, **Halloween**, **Easter**, **Chinese New Year** (style *Landscape*), only in season | The season's movies and shows from Pluto TV, and CCTV's Spring Festival Gala; the row is added and removed by [`scripts/seasonal/`](../seasonal/README.md): see [Seasonal](#seasonal) |
| [`service.livingroom.ads`](service.livingroom.ads/) | *(none, runs in the background)* | During ad breaks, an **AD** badge on the Now playing tile, the small video window and the web remote: see [Ad Break Badge](#ad-break-badge) |
| [`service.livingroom.breaks`](service.livingroom.breaks/) | *(none, runs in the background)* | During ad breaks, mutes the ads and covers them with a quick quiz (football and general), kid-safe memes and "on this day": see [Break Time](#break-time) |
| [`service.livingroom.viz`](service.livingroom.viz/) | *(none, runs in the background)* | A music visualizer while a radio station plays, set up to look good on the Pi: one you choose in the web remote, or a different look per station: see [Visualizer Shuffle](#visualizer-shuffle) |

## Install

From this folder on your computer:

```bash
scp -r plugin.program.summary plugin.video.continuewatching plugin.program.browsetile script.livingroom.power script.livingroom.message service.livingroom.alerts service.livingroom.ads service.livingroom.breaks service.livingroom.viz plugin.video.livingroom.link root@192.168.1.3:/storage/.kodi/addons/
ssh root@192.168.1.3 'kodi-send --action=UpdateLocalAddons'
```

The power and message add-ons are enabled like the others (*Program add-ons →
TV Power (CEC)* and *TV Message*), or over the network:

```bash
for id in script.livingroom.power script.livingroom.message; do
  curl -s -H 'Content-Type: application/json' http://192.168.1.3:8080/jsonrpc \
    -d '{"jsonrpc":"2.0","id":1,"method":"Addons.SetAddonEnabled","params":{"addonid":"'$id'","enabled":true}}'
done
```

It needs CEC on in Kodi (*Settings → System → Input → Peripherals → CEC
adapter*, on by default in LibreELEC) and on the TV (LG: *SimpLink*).

Then in Kodi, *Settings → Add-ons → My add-ons*: enable **Summary** and
**Browse Tile** (Program add-ons), **Continue Watching** (Video add-ons) and
**Emergency Alerts**, **Ad Break Badge**, **Break Time** and
**Visualizer Shuffle** (Services). Add the rows in
*Skin settings → Customise shortcuts → Widgets* (row source: *Add-ons → …*),
or over SSH with these paths:

| Row | Path | Style |
|---|---|---|
| Summary | `plugin://plugin.program.summary/` | Banner |
| Continue watching | `plugin://plugin.video.continuewatching/?reload=$INFO[Window(Home).Property(ContinueWatching.Reload)]` | Landscape |
| Browse (Live TV, Games, Movies, Music) | `plugin://plugin.program.browsetile/?screen=tvguide`, `?screen=games,itchio`, `?screen=movies`, `?screen=radio` | Banner |
| itch.io row on Games | `plugin://plugin.program.itchio/?row=homebrew`: [`scripts/itch-games/games-menu.py`](../itch-games/games-menu.py) adds it | Landscape |
| Seasonal row on Home | `plugin://plugin.video.seasonal/?season=<id>&reload=$INFO[Window(Home).Property(Seasonal.Reload)]`: [`scripts/seasonal/`](../seasonal/README.md) adds and removes it | Landscape |

To update an add-on, copy its folder again and restart Kodi.

## Emergency Alerts

`service.livingroom.alerts` shows only real emergencies, each once, as
Kodi's notification in the corner for 20 seconds:

```
┌──────────────────────────────────────┐
│ ⚠ Tornado Warning · Mayfield, KY     │
│   Until 5:45 PM · Graves             │
└──────────────────────────────────────┘
```

It checks every 5 minutes (the first check 30 seconds after Kodi starts):

| Source | Places | What pops up |
|---|---|---|
| **US National Weather Service** (`api.weather.gov`, active alerts for a point) | Tempe, Mayfield KY | Tornado, hurricane, extreme wind, tsunami, flash flood, dust storm and extreme heat **warnings**. A warning the NWS tags as catastrophic shows as *Tornado Emergency* / *Flash Flood Emergency*. Watches, advisories and statements don't |
| **USGS earthquakes** (the M4.5+ feed of the last day) | Tempe, Mayfield KY, Panama City | Magnitude 5 or more within 150 miles, in the last 6 hours |

The NWS only covers the US, so Panama City gets earthquakes only. Times are
the Pi's (Phoenix). The places, events and limits are at the top of
[`alerts.py`](service.livingroom.alerts/alerts.py); `python3 alerts.py` on a
computer prints what the TV would show right now.

- **Once each:** what has been shown is kept in `seen.json` in the add-on's
  data folder for 3 days, so a restart doesn't show it again. When the NWS
  updates a warning (a new message that references the old one), it doesn't
  pop up again either.
- **Offline:** a source that fails is skipped and logged (`[alerts]` in
  Kodi's log); the next check tries again.

**Turn off the weather add-on's own popups.** Open-Meteo makes its own
"alerts" from the forecast (over 40 °C, heavy rain, a thunderstorm in
Panama…) and pops them up every 30 minutes. Switch them off for each
location: *Settings → Services → Weather → Settings → Locations*, then
**Notifications** off under each place. The weather itself is unchanged.

## Ad Break Badge

Free streaming TV (Pluto TV, and many of the free channels in Live TV)
stitches its ads into the stream, so to Kodi a channel or a Pluto movie is
one long video. `service.livingroom.ads` reads the stream's playlist, which
does say which parts are ads, and during a break shows a yellow **AD**
badge on the picture of what's playing:

- on the **Now playing** tile in *Options* (over its round thumbnail),
- on the **small video window** in the bottom-right corner while you browse,
- on the **web remote**'s now-playing picture (bar and full player), straight
  away over the WebSocket.

| What's playing | How the ads are spotted | How close |
|---|---|---|
| **Pluto TV movies** (Movies library) | The movie's whole playlist, ads included, is read when it starts; segments that aren't the movie (`/clip/`) are ads | Exact |
| **Pluto TV channels** | Same rule (`/clip/` or `/live/` is the programme, everything else an ad or a Pluto promo) | A few seconds |
| **Wurl, Stirr and others** | `#EXT-X-CUE-OUT` … `#EXT-X-CUE-IN` around each break | A few seconds |
| **Amagi** | Each segment's link says `media_type=C` for the programme | A few seconds |
| **Anything else** (YouTube, the Internet Archive, channels that don't mark their ads) | Never labelled | — |

**Live channels are an estimate.** The service can't see Kodi's own copy of
the playlist, so it reads the channel itself every few seconds and works out
where Kodi is: Kodi's HLS reader starts three segments (about 18 s) behind
the newest one, then plays at normal speed. If the badge comes on early or
late on live channels, change *Extra delay for live channels* in the
add-on's settings (positive: later). A channel whose playlist says nothing
about ads is left alone after 15 minutes.

**Skin updates.** The badge is two small additions to Arctic Fuse 2's files
(`Includes_ButtonMenu.xml`, `Custom_1124_Dialog_PIP.xml`), marked
`<!-- livingroom-ads -->`, with the skin's own copies kept next to them as
`*.orig-livingroom-ads`. A skin update replaces those files, so the service
checks at start-up and every hour and adds the badge again (and reloads the
skin when nothing is playing). If an update changes those parts of the skin
too much, it leaves them alone and says so in Kodi's log (`[ads]`). To take
the badge out of the skin, disable the add-on and run:

```bash
ssh root@192.168.1.3 'kodi-send --action="RunScript(special://home/addons/service.livingroom.ads/skinpatch.py,remove)"'
```

**For other add-ons** (such as something to show during the breaks): the
service keeps `Window(Home).Property(LivingRoom.Ad)` (`true` during a break)
and `LivingRoom.Ad.Info`, JSON with `ad`, `kind` (`movie`/`live`), `source`,
`left` (seconds left in the break, when known), `next` (seconds to the next
break, when known), `at` and `exact`, and announces each change as
`JSONRPC.NotifyAll` (sender `livingroom.ads`, message `ad`). Movies know
every break in advance; live channels see about 18 s ahead.

On a computer, `python3 adbreaks.py <playlist.m3u8>…` shows how a playlist
is read (`A` ad, `.` programme, `?` unmarked), and `python3 make-badge.py`
draws the badge again.

## Break Time

`service.livingroom.breaks` uses the Ad Break Badge's
`LivingRoom.Ad.Info` (so it needs that add-on). While a break is on and the
video is full screen, it mutes Kodi's sound (not the TV's) and covers the
picture with cards for the family over a slowly drifting aurora, then goes
away and unmutes when the show comes back:

```
 Break time                                         ┌──────────────┐
 The ads are on mute. The show comes back by itself.│ Back in 1:42 │
                                                    └──────────────┘
                             ( MEDIUM )
                      FOOTBALL  ·  THE AMERICAS
            Panama's national team is nicknamed "Los...?"

     ┌─────────────────────────┐   ┌─────────────────────────┐
     │ (A) Canaleros           │   │ (B) Ticos               │
     └─────────────────────────┘   └─────────────────────────┘
     ┌─────────────────────────┐   ┌─────────────────────────┐
     │ (C) Catrachos           │   │ (D) Cuscatlecos         │
     └─────────────────────────┘   └─────────────────────────┘
                                                    Answer in 7
     ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

        OK shows the answer · Back: to the show · Up/Down: change channel
```

| Card | From | Kept fresh |
|---|---|---|
| **Football questions** | [`football.txt`](service.livingroom.breaks/football.txt), about 500 written for Break Time: England (Premier League, FA Cup, the Lionesses…), Europe (Champions League, La Liga, Serie A, Bundesliga, the Euros) and the Americas (World Cup, Copa América, Libertadores, MLS, Liga MX, Panama), plus the rules | Ships with the add-on; add lines to the file (its header says how) and check it with `python3 cards.py football` |
| **General questions** | [Open Trivia DB](https://opentdb.com): easy, medium and hard, from 16 categories (General knowledge, Science & nature, Geography, History, Animals, Sports without football…). Only short ones: a question of 80 letters at most, answers of 26 | Weekly; a question isn't asked again until all of its level have been |
| **Memes** | The family's gallery (`https://www.jraleman.com/memes/`, the *Meme gallery* setting). **Only the memes listed in [`memes-allowed.json`](service.livingroom.breaks/memes-allowed.json) show** | The list of pictures daily, and 12 new pictures a day (80 kept on the Pi) |
| **On this day** | Wikipedia's selected events for today, with the article's picture | Daily |

Questions come in rounds of two, a football one and a general one, with a
meme or "on this day" between rounds. Every break starts easy and gets
harder round by round: easy, medium, hard, then easy again (the level is
on the card, green, amber or red). Each question gives 10 s to think
before the right answer turns green for 5 s, and the cards are fitted to
the time left in the break when it's known. When nothing has been fetched
yet (no network), the football questions still play, and the other cards
are little stretch-and-breathe breaks instead.

**Kids watch, so the content is filtered.** The gallery has adult memes,
and only some are named `NSFW_`, so it works from an allowlist instead.
On 2026-12-04, all 436 memes were looked at: 188 are kid-safe and allowed,
and the other 248 were left out (adult, crude, scary, political or
religious). A meme added to the gallery later doesn't show until its hash
is added to `allowed` (Kodi's log says how many are waiting:
`[breaks] memes: N new in the gallery`). On the TV, **Menu** (long OK) on a
meme hides it on that TV for good. Trivia questions and "on this day"
events that mention war, killing, crime, disasters, drugs, alcohol and the
like are dropped ([`cards.py`](service.livingroom.breaks/cards.py),
`NOT_FOR_KIDS`); the football questions were written to be kid-safe from
the start. Wikipedia's selected events lean heavily that way, so
most days only about half of them show.

The remote while it's up: **OK** or **Right** next card (on a question,
the answer first), **Back** back to the show for the rest of that break,
**Up/Down**, channel and number keys, **Stop**, **Pause** and **Info**
close it and do their usual job.

**On or off for the house** from any phone: the web remote's full player
has a **Cover ads with cards** switch while a video plays (yellow: on). It's
the add-on's *Cover ad breaks* setting, so it stays as it was left, for
everyone. Off during a break: the cover goes and the sound comes back at
once; on during a break: the rest of it is covered. The service keeps
`Window(Home).Property(LivingRoom.Breaks)` = `{"on": true|false}` (empty when
Break Time isn't running), changes it on `JSONRPC.NotifyAll` from sender
`livingroom.breaks`, message `set`, data `{"on": …}`, and announces message
`state` with the same JSON.

**Live TV: 3 s early.** The badge's live estimate runs a few seconds late,
but it reads the stream ahead of the picture, so it often knows a break is
coming (`next` in `LivingRoom.Ad.Info`). Break Time comes up that many
seconds before the badge would (*Come up this early on Live TV*, 0–10,
default 3), and still leaves when the badge says the break is over, so the
end isn't cut short. A predicted break that doesn't come is uncovered again
within 5 s. This is better than a negative `live_delay` on the badge, which
moves the end earlier too.

Settings (*Services → Break Time → Configure*): covering on or off, how
early on Live TV, Live TV and/or movies, mute or not, leave breaks shorter
than 15 s alone, and each kind of card on or off (football and general
questions separately).

To try it without waiting for an ad (sound is never muted in a preview):

```bash
ssh root@192.168.1.3 'kodi-send --action="RunScript(service.livingroom.breaks,preview,40)"'          # a 40 s break
ssh root@192.168.1.3 'kodi-send --action="RunScript(service.livingroom.breaks,preview,30,meme)"'     # one kind: football, trivia, quiz (both), history, meme, pause
ssh root@192.168.1.3 'kodi-send --action="RunScript(service.livingroom.breaks,refresh)"'             # fetch all the cards again
```

On a computer, `python3 cards.py trivia|history|memes` fetches into
`./cards-test` and prints a few cards, `python3 cards.py football` checks
`football.txt`, and `python3 make-art.py` draws the textures (the two
aurora fields included) and icon again. Live TV breaks are only as well timed as the Ad
Break Badge's estimate (a few seconds); if the cover comes up late or early
on live channels, adjust that add-on's *Extra delay*.

## Visualizer Shuffle

While a radio station plays, Kodi shows its music screen full screen, and
that's black unless a **visualizer** is set. Four come from Kodi's own
repository, and `service.livingroom.viz` sets each one up to look its best
on the Pi 5:

| Visualizer | What it shows |
|---|---|
| **projectM** (`visualization.projectm`) | Swirls, tunnels and fractals: 52 hand-picked Milkdrop presets, shuffled, a new one every 30 s, at *High* quality |
| **Shadertoy** (`visualization.shadertoy`) | Glowing rings, galaxies, tunnels and waves: 13 hand-picked shaders, mostly at 60 fps |
| **Spectrum** (`visualization.spectrum`) | Bars in 3D, the tallest setting |
| **Waveform** (`visualization.waveform`) | The sound wave as a thick rust line on the house navy |

On **Shuffle** (the start), each radio station that starts gets the other of
projectM and Shadertoy, on a random look; or one visualizer stays. The web
remote's **Visualizer** menu (in the full player, while a station plays on
the TV) switches, and the TV changes straight away. The station and song
are left to the skin's own overlay (it shows them for a few seconds as the
screen opens), unchanged.

Why the picks: out of the box, projectM runs through about 4,000 presets.
On the Pi 5 many come out as a white or blank screen (their shaders don't
translate to OpenGL ES) or run at 6-15 fps. A sweep of 182 of them, with a
screenshot and the frame rate of each, kept the 52 in
[`resources/projectm.txt`](service.livingroom.viz/resources/projectm.txt).
Shadertoy starts on a plain LED bar graph; 6 of its 29 shaders are desktop
OpenGL only, and a few more are grey or a thin line, so
[`resources/shadertoy.txt`](service.livingroom.viz/resources/shadertoy.txt)
keeps 13. Spectrum's *wireframe* and *points* modes need desktop OpenGL, so
on the Pi it's always filled bars.

Install the four, one at a time (each may ask *Add-on required… Would you
like to download this add-on?* on the TV: answer **Yes**; over the network,
JSON-RPC `Input.Left` then `Input.Select`), then the service:

```bash
for id in visualization.projectm visualization.spectrum visualization.shadertoy visualization.waveform; do
  ssh root@192.168.1.3 "kodi-send --action='InstallAddon($id,true)'"; sleep 30
done
curl -s -H 'Content-Type: application/json' http://192.168.1.3:8080/jsonrpc \
  -d '{"jsonrpc":"2.0","id":1,"method":"Addons.SetAddonEnabled","params":{"addonid":"service.livingroom.viz","enabled":true}}'
```

The visualizers move more smoothly with Kodi's screen at 60 Hz
([02 · Step 5](../../docs/setup-guide/02-pi5-libreelec.md#step-5-picture-settings)):
Shadertoy and Spectrum then run at 60 fps (projectM keeps to 30).

How it works:

- The visualizer is Kodi's `musicplayer.visualisation` setting (*Settings →
  Player → Music → Visualisation*). Kodi loads it only when the music screen
  opens, so changing the setting while it's on screen shows nothing; the
  service then goes Home and back (a blink). `Visualisation.Name` follows
  the setting, not what's on screen, so it can't tell whether that's needed:
  any change, and any choice from the web remote, reloads.
- On start (and whenever it's restarted) the service copies the projectM
  picks to `addon_data/service.livingroom.viz/projectm/` and writes
  `shadertoy.json` there (from Shadertoy's own `presets.json`, so its
  updates carry over), then points the two visualizers at them and sets
  Spectrum and Waveform. It changes a visualizer's settings **only while
  none is on screen**: projectM crashes Kodi when its settings change under
  it. Changing them by hand (*Add-ons → Visualisations*) is overwritten at
  the next start; edit the two lists instead.
- A new look per station: `Action(NextPreset)` for projectM (it ignores
  `RandomPreset`, but *next* is random while its own shuffle is on),
  `Action(RandomPreset)` for Shadertoy.
- The choice comes as `JSONRPC.NotifyAll` (sender `livingroom.viz`, message
  `set`, data `{"viz": "shuffle"}` or an add-on ID), is kept in the add-on's
  settings, and is in `Window(Home).Property(LivingRoom.Viz.Mode)`.
- Shuffle picks on `onAVStarted` when `Pvr.IsPlayingRadio`, so it works
  however the station was started (the TV's remote, the web remote, the
  Music row).
- Without the service, the web remote's menu still sets one visualizer
  (no Shuffle, and the visualizers' own defaults).

## Chat

A cute chatroom for the house. Two add-ons:

- **`webinterface.livingroom.chat`**, the chat for phones and computers.
  The house uses it in the web remote's **Chat** tab. Kodi serves every web
  interface add-on at `/addons/<id>/`, next to the remote at `/`, so the
  remote loads the chat from there (`chat.js`) and needs no server of its
  own. The same chat is also a page on its own, at
  `http://<TV>:8080/addons/webinterface.livingroom.chat/`, for guests (the
  TV's QR code) and as a home-screen app of its own (*Chat*).
- **`script.livingroom.chat`**, on the TV: a background service that keeps
  the messages, and the TV panel (**Options → Chat**).

On the phone, the first visit asks for a name and a critter (12 to pick from,
each with its own pastel); in the remote, *Not now* puts it off until you
send or react, while the page on its own needs a name first. Your name and
critter at the top right change them.
Messages are felt patches in their critter's colour, yours on the right. A
message that's only emoji shows big, without a patch. **Hold** a message (or
right-click, or Enter on a keyboard) for the reactions *Love, Haha, Like,
Wow, Sad, Party*; **double-tap** adds a heart. Everyone gets one reaction per
message: picking another replaces it, picking the same one removes it. Tap a
reaction under a message to add or remove yours. "*Leo is typing*" shows with
hopping dots while someone types.

- **Replies:** the tray that opens when you hold a message ends with a reply
  arrow. The message you answer shows above the box (× drops it), and the
  reply carries a faded quote of it; tap the quote to jump to the original.
- **@mentions:** typing `@` lists everyone in the chat (who's here, and who
  has written); picking one puts `@Name` in the text. A message that mentions
  you has a gold ring on your phone, with your name lit up.
- **Play on TV:** under a message with a link (YouTube, TikTok, Twitch… or a
  video file), a card with **Play on TV** and **Queue**, for anyone. It uses
  the remote's own link handling (`links.js`, loaded from the remote at
  `/links.js`), so a link plays exactly as from *Send*. *Queue* adds it after
  what's playing; with nothing on it plays straight away, and Live TV has no
  queue, so it says so. Without the remote as Kodi's web interface the cards
  don't show.
- **Who's here:** the critters of everyone else who has the chat open, under
  the title (*Leo and Ana are here*). In the remote, that's while the Chat
  tab is on screen.
- **Seen by:** tiny critters under the last message, of those who have read
  it (not who wrote it, and not you). You've read a message when the page is
  in front and scrolled to the bottom.
- **Unread:** the remote's **Chat** tab shows how many messages from others
  you haven't read (a number, nothing pops up), and the page on its own counts
  them in its title: *(2) Living room chat*. Opening the chat goes to the
  first one, under a rust **New** line, or to the bottom when there's none.
  Scrolled up a long way, a button at the bottom right goes back down (rust,
  with the count, when something new came in).

The TV is never one of the people: it doesn't show in *Who's here* or
*Seen by*.

On the TV, **Options → Chat** opens a panel on the right, over whatever is on.
The message in focus grows to show all of it and who reacted. **OK** on a
message reacts (as *Living Room TV*), **Say something** types a message from
the TV, **Join** shows QR codes for guests (below), **Clear chat** empties
the chat for everyone (after a Yes/No that starts on *Keep them*), and
**Back** closes it. Replies start with a faded
*Replying to Leo: …*, and @mentions are in bold. It follows the chat live while it's open.
**Nothing opens it by itself:** a new message doesn't open the panel or pop up
on the TV. Kodi's fonts have no emoji, so the TV leaves them out of the text
(a message that's only emoji says *sent an emoji*).

**Join** swaps the messages for QR codes (Back, or the button, now called
*Messages*, brings them back). A phone's camera reads them; no app needed:

- **The chat:** `http://<TV>:8080/addons/webinterface.livingroom.chat/`, made
  from the TV's address each time, so it follows the TV if its address changes.
- **The Wi-Fi**, if it's set: guests can't open the chat before they're on the
  home Wi-Fi, so then there are two codes side by side, *1 · The Wi-Fi* and
  *2 · The chat*. Set it on the TV: *Add-ons → My add-ons → Program add-ons →
  Chat → Configure*: the network's name, its security (WPA/WPA2/WPA3, WEP or
  none) and password. (The web remote's pop-up keyboard makes the typing
  easier.) An empty name means no Wi-Fi code. The password stays in Kodi's
  settings on the TV, never in this repository, but anyone in the room can
  scan it off the screen.

The codes are drawn on the TV by [`qr.py`](script.livingroom.chat/qr.py)
with the `qrcode` module (`script.module.qrcode`, from Kodi's repository;
TMDb Helper already installs it), as PNGs in the add-on's data folder. It's an
optional dependency: without it, *Join* shows the address as text.

How it works:

| | |
|---|---|
| Sending | A Kodi announcement, `JSONRPC.NotifyAll` with sender `livingroom.chat`: `say`, `react`, `typing`, `here`, `gone`, `read` or `clear` |
| Keeping | The service hears them (`xbmc.Monitor.onNotification`), gives each message an id and the TV's time, keeps the last **100** in `chat.json` in its data folder (so they survive restarts) and in the Home window property `LivingRoom.Chat`, then announces `said` / `reacted` / `cleared`. Ids keep counting after a clear |
| Replies and mentions | `say` can carry `reply` (the id answered) and `at` (`{uid: name}`). The service keeps a copy of the quoted message (140 characters) in the reply, so the quote outlives the original, and keeps only the mentions whose `@Name` is in the text |
| Who's here | An open, visible page says `here` every 15 seconds and `gone` when it's hidden or closed. The service forgets anyone silent for 40 seconds, keeps the list in `LivingRoom.ChatHere` and announces `present` when it changes |
| Seen by | A page says `read` with the newest message once it's on screen. The service keeps each person's newest in `LivingRoom.ChatSeen` (and `chat.json`) and announces `seen` |
| Live updates | Phones hear all of it on Kodi's WebSocket (port 9090). In the remote, the chat shares the remote's own WebSocket. Without it, the chat reads the history every 3 seconds while it's on screen (every 15 otherwise: for the tab's count, and the title of the page on its own in a background tab) |
| History | The chat reads the three properties with `XBMC.GetInfoLabels` when it starts and after the WebSocket reconnects |
| One chat, two pages | `chat.js` is the chat itself: `LivingRoomChat.mount(element, options)` draws it in the element's shadow root with `chat.css`, so the remote's styles and the chat's never meet. The remote mounts it in its Chat tab (and tells it when the tab is on screen); `index.html` and `page.css` here mount it alone. Both pages are on the TV's address, so they share who you are and what you've read (`localStorage`: `chat.uid`, `chat.me`, `chat.read`) |
| Sent twice | Each message carries an id from the phone (`cid`); a retry with the same id isn't stored again. A message with no `said` after 8 seconds says *Not sent. Tap to try again* |
| Who's who | A random id per browser (`localStorage`), so changing your name or critter keeps your old messages on your side |

The protocol is described at the top of
[`chat.py`](script.livingroom.chat/chat.py). The critters and reactions are
listed in both `chat.py` and `chat.js`; change them together.
Without the TV add-on, the page says so at the top.

**Install** (from this folder):

```bash
scp -r script.livingroom.chat webinterface.livingroom.chat root@192.168.1.3:/storage/.kodi/addons/
ssh root@192.168.1.3 'rm /storage/.kodi/addons/script.livingroom.chat/make-art.py; kodi-send --action=UpdateLocalAddons'
for id in script.livingroom.chat webinterface.livingroom.chat; do
  curl -s -H 'Content-Type: application/json' http://192.168.1.3:8080/jsonrpc \
    -d '{"jsonrpc":"2.0","id":1,"method":"Addons.SetAddonEnabled","params":{"addonid":"'$id'","enabled":true}}'
done
```

Then put **Chat** in the Options panel, above *Quit*. The skin's menu
editor only offers windows and add-ons, so edit its file and rebuild:

```bash
ssh root@192.168.1.3 'python3 - <<EOF
import json
p = "/storage/.kodi/userdata/addon_data/script.skinvariables/nodes/skin.arctic.fuse.2/skinvariables-shortcut-powermainmenu.json"
menu = [i for i in json.load(open(p)) if i.get("guid") != "guid-livingroom-chat"]
chat = {"icon": "special://skin/extras/icons/comments.png", "label": "Chat",
        "path": "RunScript(script.livingroom.chat)", "target": "", "guid": "guid-livingroom-chat"}
menu.insert(next((n for n, i in enumerate(menu) if i.get("path") == "Quit()"), len(menu)), chat)
json.dump(menu, open(p, "w"), indent=4)
EOF
kodi-send --action="RunScript(script.skinvariables,action=buildtemplate,force)"'
```

(Add `,no_reload` after `force` while something's playing; it then shows
from the next restart, as for the [side menu](../../docs/setup-guide/02-pi5-libreelec.md#ok-moves-into-the-rows).)

**Empty the chat:** **Clear chat** in the TV panel. Without the TV at hand,
switch the Chat add-on off, delete its `chat.json`, and switch it on again
(ids then start from 1; the phones notice and count unread from there):

```bash
set_chat() { curl -s -H 'Content-Type: application/json' http://192.168.1.3:8080/jsonrpc \
  -d '{"jsonrpc":"2.0","id":1,"method":"Addons.SetAddonEnabled","params":{"addonid":"script.livingroom.chat","enabled":'$1'}}'; }
set_chat false; sleep 3
ssh root@192.168.1.3 'rm -f /storage/.kodi/userdata/addon_data/script.livingroom.chat/chat.json'
set_chat true
```

**Pictures and fonts:** the critters and reactions are
[Twemoji](https://github.com/jdecked/twemoji) 15.1 (CC-BY 4.0, licence in
`webinterface.livingroom.chat/art/`): SVG on the page, 128 px PNG for the TV
(`rsvg-convert`). The panel's textures and both icons are drawn by
[`make-art.py`](script.livingroom.chat/make-art.py) (Pillow, on a computer;
it isn't needed on the TV). The font is the remote's, Rubik (SIL Open Font
License, served from the TV).

> No password, like the remote: anyone on your Wi-Fi can read and write the
> chat, and clear it (only the TV panel has the button, but the announcement
> isn't checked). Never forward port 8080 on the router.

## Gamepad

A phone as a game controller for the TV's games (see
[04 · RetroPlayer and controllers](../../docs/setup-guide/04-retroplay-controllers.md)),
shaped and coloured like the 8BitDo SNES-style pad (light grey, with blue,
green, red and yellow X Y A B): a D-pad, A B X Y (Nintendo style: A on the
right, B at the bottom), two analog sticks under them for N64 and PlayStation
games, L and R, Select and Start, and Home. The D-pad and both sticks are
there all the time. Two add-ons:

- **`webinterface.livingroom.pad`**, the page, at
  `http://<TV>:8080/addons/webinterface.livingroom.pad/`. The remote's header
  has a button for it (a gamepad). *Add to Home Screen* makes it an app of its
  own (*Gamepad*), which opens full screen and sideways on Android.
- **`service.livingroom.gamepad`**, on the TV: turns each phone into a gamepad
  Kodi sees as a real one (Linux `uinput`), *Phone Pad 1* to *4*.

It only works sideways: a phone held upright shows the pad turned a quarter
turn, so turn the phone to its left. On Android the button at the top right
goes full screen and holds it sideways.

| | |
|---|---|
| Players | Each phone that opens the page gets a pad of its own, 1 to 4, shown at the top (the lit dot). A fifth hears *All 4 pads are in use* until one is free. Which player each pad is in a game is set in the game's menu (*Players*), as with real controllers |
| Coming back | A phone that locks or drops off the Wi-Fi lets go of every button at once, and gets its own pad back if it returns within 2 minutes; after that another phone can have it, and the pad is unplugged |
| Touch | Each finger belongs to what it first touched. The D-pad follows a sliding thumb, diagonals too; a thumb between two of A B X Y presses both; a stick follows its thumb anywhere until it lets go. Android phones buzz on each press |
| Home | In a game: the game's menu (save, load, settings, quit); Home again closes it. Anywhere else: Kodi's Home screen |
| Menus | The pad also moves around Kodi: the D-pad, A to choose, B to go back |
| Button maps | Written for Kodi Default (both sticks too) and Super Nintendo when the service starts (`userdata/addon_data/peripheral.joystick/resources/buttonmaps/xml/linux/Phone_Pad_*`), so Kodi doesn't ask to map a new controller. A map changed in Kodi's controller settings is kept; the one-stick maps of version 1.0 (`Phone_Pad_*_12b_2a.xml`) are removed |
| Speed | Kodi's own WebSocket hands messages to add-ons in batches about every 100 ms, too slow for games, so the service listens on a WebSocket of its own, port **9095**, and only takes pages served by the TV |
| Keyboard | On a computer: arrows, X = A, Z = B, S = X, A = Y, Q = L, W = R, Enter = Start, Shift = Select |

The protocol is described at the top of
[`service.py`](service.livingroom.gamepad/service.py), the buttons' order in
[`uinput.py`](service.livingroom.gamepad/uinput.py) and the page's `app.js`;
change them together.

**Install** (from this folder):

```bash
scp -r service.livingroom.gamepad webinterface.livingroom.pad root@192.168.1.3:/storage/.kodi/addons/
ssh root@192.168.1.3 'kodi-send --action=UpdateLocalAddons'
for id in service.livingroom.gamepad webinterface.livingroom.pad; do
  curl -s -H 'Content-Type: application/json' http://192.168.1.3:8080/jsonrpc \
    -d '{"jsonrpc":"2.0","id":1,"method":"Addons.SetAddonEnabled","params":{"addonid":"'$id'","enabled":true}}'
done
```

## itch.io

`plugin.program.itchio` puts indie games from [itch.io](https://itch.io) on
the Games menu: **Homebrew**, new games for the Game Boy, GBA, NES, SNES,
Mega Drive, Master System and Game Gear, downloaded to the TV and played by
RetroPlayer. Games downloaded to this TV and games you own on itch.io come
first, so the row is never empty (Arctic Fuse 2 shows a *No Results* card in
an empty row). The **itch.io** tile in the Browse row has the whole shelf,
with *Ready to play* and *My library* folders. Browser games were tried and
dropped on 2026-12-09 (too many moving parts). OK plays; long OK has the game's page, *Remove* and *Buy*
(a QR code for its itch.io page: nothing is bought on the TV).

The catalog is built on the Pi daily by
[`scripts/itch-games/build-itch-games.py`](../itch-games/build-itch-games.py);
everything about it, the install and the API key is in
[`scripts/itch-games/README.md`](../itch-games/README.md).

| File | What |
|---|---|
| [`default.py`](plugin.program.itchio/default.py) | The rows, the Browse screen, downloads, playing, the game page |
| [`resources/lib/itchapi.py`](plugin.program.itchio/resources/lib/itchapi.py) | itch.io's API, for downloads (the key in `/storage/itch-games/api-key`) |
| [`resources/skins/default/1080i/script-itchio-game.xml`](plugin.program.itchio/resources/skins/default/1080i/script-itchio-game.xml) | The game page |

`python3 make-art.py` draws the icon again.

## Play Link

`plugin.video.livingroom.link` plays page links that aren't YouTube: the web
remote sends them to `plugin://plugin.video.livingroom.link/?url=<link>`.
[yt-dlp](https://github.com/yt-dlp/yt-dlp) finds the video behind the page
and Kodi plays it: HLS streams (live channels, most videos) through
`inputstream.adaptive`'s master playlist, so Kodi picks the quality and gets
the sound even when it's a separate track; files directly, up to 1080p.

**yt-dlp itself** isn't in Kodi's repository: `script.module.youtube.dl` there
is the old youtube-dl, which no longer handles Instagram, TikTok or Kick. So
the add-on downloads the official release (`yt-dlp`, a zip that Python imports
directly, about 3 MB) from GitHub into its data folder, checks it against the
release's `SHA2-256SUMS`, and keeps it fresh: its service looks a minute after
Kodi starts and then every 6 hours, and updates when the copy is more than a
day old and a newer release is out. A failed update keeps the copy it has.
The first link ever played waits for the download (a notification says so).

**What plays** (tested 30 November 2026, without accounts):

| Platform | Works | Notes |
|---|---|---|
| Twitch | Live channels, past broadcasts, clips | A channel that isn't live says so |
| Kick | Live channels, videos, clips | |
| Instagram | Public reels and videos | Posts that need a login don't play |
| TikTok | Public videos | A few are blocked in some countries |
| X | Videos in public posts | |
| Facebook | Public videos and reels | |
| Vimeo | Public videos | `vimeo.com/<id>` is opened as `player.vimeo.com/video/<id>`: the page wants a login, the player doesn't. Embed-only videos don't play |
| Dailymotion | Videos | |
| SoundCloud | Tracks | Normally through the official add-on (see above) |
| Reddit | **No** | Reddit now wants a login for every video |

When a link can't play, a notification on the TV says why in a few words
(*That channel isn't live right now*, *That one needs a login on the site*,
*Blocked in this country*, *That video is gone*…); the full reason is in
Kodi's log (`[playlink]`).

`python3 resolve.py <link>…` on a computer prints what the TV would play for
each link (it keeps its own yt-dlp in `~/.cache/livingroom-link`).

Install it like the others (it needs `inputstream.adaptive`, which LibreELEC
has) and enable it: *Video add-ons → Play Link*, or `Addons.SetAddonEnabled`
as for the power add-on.

### SoundCloud and Spotify Connect

- **SoundCloud** (optional): *Install from repository → Kodi Add-on repository
  → Music add-ons → SoundCloud*. Without it, SoundCloud links play through
  Play Link.
- **Spotify Connect** (needs Spotify Premium): *Install from repository →
  LibreELEC Add-ons → Services → Librespot*, and in its settings set the name
  to *Living Room TV*. Then in the Spotify app, tap the devices icon and pick
  it; the music plays on the TV. Spotify links can't be played any other way.

## Browse Tile

The last row (**Browse**) of Live TV, Games, Movies and Music. OK on those menu
items moves into their rows
([02 · OK moves into the rows](../../docs/setup-guide/02-pi5-libreelec.md#ok-moves-into-the-rows)),
so the screens they used to open get one wide tile each, drawn with Pillow
in the theme's navy and rust, with the item's menu icon:

| Path | Tile | OK opens |
|---|---|---|
| `?screen=tvguide` | **TV guide** · what's on now and next on *N* channels | The TV guide |
| `?screen=games` | **All games** · every game in your sources | Kodi's Games screen |
| `?screen=movies` | **All movies** · *N* movies, A to Z | The movie library, by title |
| `?screen=radio` | **All stations** · *N* radio stations, by genre | Kodi's Radio screen ([`scripts/radio/`](../radio/README.md)) |
| `?screen=itchio` | **itch.io** · *N* indie games for old consoles | The [itch.io](#itchio) add-on's whole shelf |

Several screens, comma-separated, make several tiles in one row: Games'
Browse row is `?screen=games,itchio`, *All games* then *itch.io*. The counts
are read from Kodi (itch.io's from its catalog) each time the row loads. Kodi caches images
by name, so a new count gets a new file in the add-on's data folder and the
old one is deleted. Like Summary, the tile has no fanart, so the tab's
background stays visible behind the rows.

## Weather Tile

No longer on Home: [Summary](#summary) shows the same weather next to the
week's events. Kept for a weather-only tile.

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

## Summary

One wide tile at the top of Home (style *Banner*, drawn with Pillow in the
theme's navy and rust), and behind it the week as text.

- **Left: the weather** Kodi already has, from your weather add-on (e.g.
  Open-Meteo, *Settings → Services → Weather*): icon, temperature,
  conditions, today's high/low, "feels like" and place.
- **Right: this week near Tempe** (today and the next six days), picked for
  people in their 20s and 30s, creatives, without kids: culture, art, music,
  LGBTQ+, tech and gaming. A headline (*THIS WEEK NEAR TEMPE · 89 EVENTS · 5
  TONIGHT*) and a paragraph: *Don't miss Holiday Drag Comedy Show (tonight
  6pm, Tempe Improv) and Game Discussion - Slay the Princess (Wed 6:30pm, Yucca
  Tap Room). Plus 44 art events, 20 concerts and 7 game nights.* The two to
  see are the best-scoring one-off events of two different kinds; when the
  paragraph doesn't fit in five lines, the last sentence is dropped.
- **OK** shows the week in Kodi's text viewer: a header for each day (*TODAY ·
  SUNDAY, NOVEMBER 29*), then each event's time and title, and under it the
  place, what kind of thing it is and whether it's free. At most 14 a day,
  the best ones, by time.
- **No fanart, on purpose:** the skin shows the focused item's fanart behind
  the rows, and this tile is focused whenever Home opens, so it would replace
  the Home background.
- **Drawn for the visible part:** the Banner tile is 1760 px wide, but with
  the side menu expanded only its left 1360 or so are on screen, so
  everything is drawn within the left 1320 px (`VISIBLE` in `default.py`).

**Where the events come from** (no API keys; all within 10 miles of Tempe):

| Source | How it's read | What's kept |
|---|---|---|
| **Eventbrite** | Its search pages, one per interest (*lgbtq, art, music, comedy, tech, gaming, film*), for the next 7 days: the results are JSON in the page (`window.__SERVER_DATA__`), with times, tags and the venue's coordinates | In-person events within 10 miles of Tempe (from the coordinates) |
| **Meetup** | Its search page (*tech, games, lgbtq, art, music*), limited to 10 miles: the results are JSON in the page (`__NEXT_DATA__`) | In-person events; RSVPs count towards the highlights |
| **Crescent Ballroom, Valley Bar** (Phoenix), **Marquee Theatre** (Tempe) | Their show listings, made by TicketWeb's WordPress plugin (`tw-*` classes; the plugin has two templates, both read) | Every show; "FREE IN THE…" in the listing marks it free |
| **Downtown Tempe** | The cards on `downtowntempe.com/events?d=next30` | Dated events; not bar specials |
| **Tempe Public Library** | Its calendar's JSON (`eeventcaldata`) | Programmes for adults only (book clubs, improv, board games, crafts) |

The City of Tempe's own calendar (tempe.gov) refuses requests that don't come
from a browser (403), so it can't be used.

**How they're picked** (all at the top of
[`events.py`](plugin.program.summary/events.py)):

- **Interests** come from the title and the source's own tags (not the
  description, which mentions too much, nor the search word, since
  Eventbrite's search is loose): *LGBTQ+, gaming, tech, comedy, art, music*.
  An event with none is left out.
- **Left out:** kids, family, teens and seniors; events for people in their
  40s and up; strip-club promotions; sports and fitness; careers, money and
  business networking; happy hours; online-only events.
- **Duplicates:** the same event from two places (the library also posts on
  Meetup) shows once, with what both know (weekly, free, RSVPs). The same
  show posted for several cities ("… Phoenix", "… Tempe") shows once, and an
  organiser shows at most 3 times a week.
- **Titles are tidied:** "FREE Tickets:" (it's marked free instead), "(Phoenix,
  AZ)", "- PHOENIX,AZ", "SUNDAY 11/29" and emoji come off; ALL CAPS becomes
  Title Case.
- **Score**, for the highlights and the 14 a day: 2 per interest; +2 for a
  show at one of the music venues, +2 for Downtown Tempe, +2 for festivals,
  parades, art walks and markets; up to +3 for Meetup RSVPs; +0.5 free; −2
  weekly.

**Fetching:** all 17 pages at once (6 at a time), about 6 seconds on the Pi,
every 3 hours. Home doesn't wait: the tile is drawn from the saved week
(`events.json` in the add-on's data folder), then the new week is fetched,
and shows the next time Home loads. Only the very first time does Home wait.
Offline, the old week stays (events that have ended drop off) and it tries
again every 15 minutes. A source that fails is skipped (the reason is in
Kodi's log, `[summary]`), and the others still show. Times are Tempe's (UTC−7
all year), whatever time zone the Pi is set to.

> Don't use `datetime.strptime` here: in Kodi's Python it fails in threads
> with *'NoneType' object is not callable*. The library's times are read
> with `datetime.fromisoformat` instead.

`python3 events.py` on a computer prints the summary and the week as the TV
shows it, and how many events each source gave.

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
[02 · The Living Room TV web remote](../../docs/setup-guide/02-pi5-libreelec.md#the-living-room-tv-web-remote).

| File | What it is |
|---|---|
| `index.html` | The page: Now playing, Home (Live TV / Movies / Music) / Remote / Send, a movie's details, the phone's radio bar, the pop-up keyboard, and its icons (inline SVG) |
| `app.css` | The look: navy velvet and rust corduroy like the couch, the TV's aurora behind; phone, tablet and computer layouts |
| `app.js` | Everything it does, through Kodi's JSON-RPC at `/jsonrpc` on the same address, so it needs no settings |
| `links.js` | Which add-on plays a link, and the platforms it knows; the [chat](#chat) loads it too, for *Play on TV* |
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
- **Home** has three views (a tab list; `#home`, `#movies`, `#music`), the
  last one kept in `localStorage`. **Live TV** rows come from `ROWS` at the top
  of `app.js`: Continue watching reads the Continue Watching add-on's folder
  (`Files.GetDirectory`), the rest are Live TV channel groups by name
  (`PVR.GetChannels`). A group that doesn't exist is skipped. Tapping a tile
  calls `Player.Open` with the channel.
- **Movies** reads the library once a minute at most (`VideoLibrary.GetMovies`)
  and makes its rows in the browser: In progress (by last played), Recently
  added (24), then a row per genre with at least `MIN_GENRE` (6) movies, by
  size. A genre row shows `ROW_MAX` (30) posters in an order that changes once
  a day, then a *See all* tile that opens the whole genre as a grid (the phone's
  Back button closes it). A poster opens the details (`VideoLibrary.GetMovieDetails`)
  in a `<dialog>`: a sheet on phones, a card in the middle from 600 px. A movie
  whose file is under `Pluto TV/` has ads. *Play* is `Player.Open` with the
  `movieid` and `options.resume`; *Add to queue* is `Playlist.Add` to the
  playing playlist.
- **Music** is the radio genres, which are the Radio instance's channel groups
  (`PVR.GetChannelGroups` with `channeltype: "radio"`, Kodi's own *All
  channels* left out), then the Live TV groups in `MUSIC_TV` (Plena mixes).
  Rows keep their place by name, so a refresh doesn't scroll them back.
  **Favourites** are station names in `localStorage` (`fav-stations`; the channel
  numbers can change). A logo that's a file on the TV box (the stand-ins from
  `scripts/radio`) is fetched as `image://pvrchannel_radio@<path>/`, the name
  Kodi caches it under; Kodi's web server won't hand out the plain path.
- **Play on: This phone** plays a station in an `<audio>` element on the phone.
  Kodi doesn't give out a channel's stream address, so `build-radio.py --web`
  writes them to `radio.json` next to this page (the radio service does, daily)
  and the page fetches it with `cache: "no-cache"` (Kodi tells browsers to keep
  `.json` for a year). It's fetched as soon as *This phone* is chosen, because
  an iPhone only starts audio from the tap itself, not after a wait. Pausing
  stops the stream, and play starts it again, live. The Media Session API
  gives the lock screen and headphones play, pause, previous and next.
  SomaFM refuses browsers that call themselves *HeadlessChrome*, so test it
  with a normal browser.
- **Play on moves what's playing.** Choosing *This phone* while a station
  plays on the TV starts it here, and stops the TV once it's playing (if it
  can't play here, it stays on the TV). Choosing *TV* while one plays here
  starts it on the TV and stops it here; when the TV is showing something
  else (a channel, a movie), a dialog asks first: *Switch the TV to …?*
- **Bars:** while a station plays here, four small bars move in the bottom
  bar and on its tile (*On this phone*). On a computer, for streams that
  allow it (`"cors": true` in `radio.json`, the stream's
  `Access-Control-Allow-Origin`), they follow the sound: a second `<audio>`
  with `crossOrigin="anonymous"` goes through a Web Audio `AnalyserNode`.
  Other streams, and phones (sound routed through the page can stop when a
  phone locks), get a gentle animation. A stream that refuses after all is
  played again the plain way. With *Reduce motion* on, the bars stay still.
- **Visualizer** (full player, while a station plays on the TV): the TV's
  visualizers and *Shuffle*, through [Visualizer Shuffle](#visualizer-shuffle).
- **Cover ads with cards** (full player, while a video plays): turns
  [Break Time](#break-time) on or off for the whole house. Hidden when
  Break Time isn't on the TV.
- **Radio on the TV:** a channel in the audio player is a radio station.
  `MusicPlayer.Title` and `MusicPlayer.Artist` (`XBMC.GetInfoLabels`) give the
  song, and back/forward open the previous/next station of its genre
  (`Player.Open`), not Kodi's channel up/down, which runs through every
  station.
- **Search** loads every channel (`channelgroupid: "alltv"`), movie and
  station once (kept for 10 minutes) and searches them in the browser, by name
  first, then by genre (*jazz*, *horror*). Results come in a group each,
  starting with the view you're on.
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
- **TV power and restart** share the ⏻ button in the header. It opens a
  dialog, with its close button (×) focused. Its first choice turns the TV
  off, or on if it's off (below). Under *Restart the TV box*, *Restart Kodi*
  sends `Application.Quit`, and LibreELEC starts Kodi again 2 seconds later (`kodi.service` has `Restart=always`);
  *Restart the Raspberry Pi* sends `System.Reboot`. Kodi may drop the
  connection before answering, so a network error right then counts as done.
  Until the TV answers again (at most 1½ or 3 minutes), the offline banner
  says it's restarting instead of "Can't reach the TV", then a toast says
  it's back.
- **TV volume:** the web remote's −, mute and + (the player, and on phones
  the Remote tab) are the TV's own volume keys, over HDMI-CEC, as its remote
  does. The page sends `JSONRPC.NotifyAll` (sender `livingroom.power`,
  message `volume`, data `{"key": "up" | "down" | "mute"}`) and the TV Power
  add-on's background service runs `cec-ctl --to 0 --user-control-pressed
  ui-cmd=volume-up --user-control-released` (about 150 ms; held, a step every
  250 ms). The TV (an LG 65NU700BPU, CEC 1.4, never on the network) can't
  report its level or whether it's muted: CEC 1.4 only reports audio status
  for a sound system, and LG's webOS network API needs the TV on the
  network. So there's no number or slider; the TV shows its own volume bar.
  Kodi's own volume is set back to full, unmuted, each time the TV is turned
  off, so the TV does all of it. Also: `params: ["volume", "up"]` to the
  add-on, without the service.
- **TV power** (the dialog's first choice) turns the TV off if it's on, on
  if it's off; the dialog's title and choice say which. It runs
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
  working.
- **Turning the TV off leaves Kodi as the TV's own remote does, and then
  some:** nothing playing, no dialogs, Kodi's Home with the side menu on its
  first item and its rows scrolled back to the top, so the TV comes back on
  to the weather and events (the Summary row). The scroll uses Arctic Fuse
  2's own reset, as when you change side-menu items: the Home window property
  `Widgets.ResetPosition` hides the rows for a moment and they come back at
  the top (the rows are control 400; Summary is 100601). From the web
  remote, the add-on (`off`) does that before `CECStandby`: Kodi switching
  the TV off itself gets no "TV went off" news over CEC, so on its own it
  played on to a dark screen. From the TV's remote, Kodi's CEC setting *When
  the TV is switched off: Stop playback* stops it, but Kodi then returns to
  the screen the video came from; the add-on's background service
  (`service.py`) notices (on each stop, and once a minute, it asks the TV
  over CEC whether it went from on to off) and goes Home the same way. Music
  started while the TV is already off keeps playing. A phone playing a
  station itself (*Play on: This phone*) is left alone. The side menu is
  control 300 of Arctic Fuse 2's Home (`Control.SetFocus(300,0,absolute)`).
- **Good night:** from the web remote, the stop and the trip back to Home
  happen behind a full-screen "Good night!" with *Turning off the TV* and
  three dots, in one of three scenes, picked at random (never the same one
  twice in a row):
  - **TV:** a little rust TV in a nightcap looks up, yawns and falls asleep;
    Z's float up.
  - **Moon:** a sleepy crescent moon rises, the stars come out, clouds drift
    by, a shooting star, and it nods off.
  - **Lamp:** a little lamp pulls its own chain, the light goes out, the
    stars show, and it dozes off.

  It goes up before anything stops and comes down once the TV says it's in
  standby (at most about 12 seconds; at once if someone turns the TV back on
  meanwhile). Each scene is a modeless dialog
  (`resources/skins/default/1080i/script-livingroom-power-off-<scene>.xml`,
  pictures drawn by `resources/art.py` with Pillow), so Kodi goes Home
  underneath it. To see one without turning anything off:
  `Addons.ExecuteAddon {"addonid": "script.livingroom.power", "params": ["preview", "moon"]}`
  (6 seconds; `tv`, `moon` or `lamp`, or none for a random one). From the
  TV's own remote the screen is already dark, so there's no cover.
  Without the add-on the button says it's missing.
- **Chat**, the fourth tab, is the [living room chat](#chat), in the
  remote's own look: the chat fills the space between the header and the tab
  bar (on computers, a card on the left with the TV panel beside it), and the
  tab bar steps aside while you type. It only shows when the chat
  (`webinterface.livingroom.chat`) is on the TV (`Addons.GetAddonDetails`,
  asked once the TV answers); the remote then loads its `chat.js`, so the
  tab's **number** of new messages from others stays right on every tab.
  *Play on TV* under a link in the chat plays it as from *Send* (it lands in
  *Sent recently*). Keys typed in the chat stay in the chat. On phones (under
  480 px) the header shows only the temperature, not the conditions, to
  leave room for the TV's name.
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
- **Send → Play a link:** a box with the pasted link's platform logo in it, a
  strip of the platforms that work (the pasted one lights up; tapping a logo
  shows what plays from there) and one line of help. Where each link goes:

  | Link | Plays through |
  |---|---|
  | YouTube (`youtu.be/…`, `watch?v=`, `/shorts/`, `/live/`) | The official YouTube add-on (`plugin://plugin.video.youtube/play/?video_id=…`) |
  | Twitch, Kick, Instagram, TikTok, X, Facebook, Vimeo, Dailymotion, and any other page | [Play Link](#play-link) (`plugin://plugin.video.livingroom.link/?url=…`), with yt-dlp |
  | SoundCloud | The official SoundCloud add-on (`plugin.audio.soundcloud`, `/play/?url=…`) when it's installed, Play Link otherwise |
  | Spotify | Nothing: Spotify doesn't give out playable links. The line under the strip says to pick *Living Room TV* in the Spotify app ([Spotify Connect](#soundcloud-and-spotify-connect)) |
  | A media file (`.mp4`, `.m3u8`, `.mkv`, `.mp3`…) | Straight to Kodi |

  The remote asks Kodi once (`Addons.GetAddonDetails`) which of Play Link and
  SoundCloud are installed; without Play Link, links go straight to Kodi as
  before. *Add to queue* uses `Playlist.Add`. Recent links stay in the browser
  (`localStorage`), not on the TV, with the platform's logo. Opening
  `…:8080/?send=<link>` plays a link straight away. Logos:
  [Simple Icons](https://simpleicons.org) (CC0), as `<symbol id="b-…">` in
  `index.html`; dark brand colours (X, TikTok, Dailymotion) are white on the
  navy.
- **Messages:** one box and a style picker next to *Show* (the style last
  picked is remembered in the browser). Each message first sends
  `Input.ExecuteAction` `noop`, which wakes the screensaver so the message
  isn't hidden behind it and does nothing else. Then:

  | Style | On the TV | How |
  |---|---|---|
  | **Info** | Corner, 10 s, *Message*, info icon | `GUI.ShowNotification`, image `info` |
  | **Heads-up** | Corner, 15 s, *Heads-up*, warning icon | `GUI.ShowNotification`, image `warning` |
  | **Urgent** | Corner, 30 s, *Urgent*, red icon | `GUI.ShowNotification`, image `error` |
  | **Full screen** | A dialog in the middle until someone presses OK | [`script.livingroom.message`](script.livingroom.message/) via `Addons.ExecuteAddon` (JSON-RPC can't open a dialog), with the message URL-encoded: Kodi splits add-on parameters at commas |

  The last 5 messages are chips under the box (`localStorage`); a tap puts
  one back in the box, its × forgets it, and *Clear* forgets them all.
  Nothing pauses playback.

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

## Seasonal

`plugin.video.seasonal` is the row between *Continue watching* and
*Entertainment* on Home during a season: Christmas, Halloween, Easter and
Chinese New Year (in early November the row is the Panamá channel group, so
this add-on isn't used). It lists what
[`scripts/seasonal/build-seasonal.py`](../seasonal/README.md) picked that
morning, from `row.json` in its data folder:

- **Pluto TV movies** play through `plugin.video.plutovod`, with a fresh
  Pluto link and Pluto's ads (so the AD badge and Break Time work);
- **Pluto TV shows** open as a folder of episodes;
- **CCTV's Spring Festival Gala** (Chinese New Year) plays from YouTube
  through Grayjay.

The phone remote (`webinterface.livingroom`) lists the same folder for its
own copy of the row, titled from `Window(Home).Property(Seasonal.Label)`,
which the add-on sets each time it lists the row. Off-season the builder
leaves `row.json` with no items, so neither shows a row.

Its service, checking every 10 seconds, sets
`Window(Home).Property(Seasonal.Reload)` to `row.json`'s time (it's in the
row's path, so the row reloads when the builder writes new titles). When the
builder leaves a `rebuild` file, it rebuilds the skin's menu without
reloading once nothing is playing, then reloads the skin the first time Kodi
is idle on Home with the screensaver off. Asking from outside Kodi
(`kodi-send`, JSON-RPC `Addons.ExecuteAddon`) ends the screensaver, which
turns the TV on over CEC, and reloading the skin under the Kaster
screensaver crashes Kodi. Install and settings:
[`scripts/seasonal/`](../seasonal/README.md#install-on-the-pi).
