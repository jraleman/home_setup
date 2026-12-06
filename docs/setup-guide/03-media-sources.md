# 03 · Media sources

Kodi on the Pi 5 pulls from six places:

| Source | Best for | Section |
|---|---|---|
| **NAS / network share** (SMB or NFS) | Your own library, watched mainly on this TV | [A](#a-nas--network-shares) |
| **Self-hosted media server** (Jellyfin) | One library shared to Kodi *and* phones, laptops, other TVs | [B](#b-self-hosted-media-server) |
| **Streaming add-ons** | Legitimate online services (YouTube, etc.) | [C](#c-streaming-add-ons) |
| **Live TV** (IPTV Simple Client) | TV channels from an M3U playlist, with a TV guide | [D](#d-live-tv-with-iptv-simple-client) |
| **Free movies** (Internet Archive, Pluto TV) | About 430 free movies in the Movies library: public-domain classics (no ads) and Pluto TV's on-demand movies (with ads) | [E](#e-free-movies-internet-archive-pluto-tv) |
| **Free radio** (internet radio, YouTube mixes) | The Music section: radio stations by genre, and Panamanian plena mixes | [F](#f-music-free-radio-by-genre) |

You can use all of them at once. Pick one *primary* way to browse your own
library, either Kodi's library (A) or Jellyfin (B). Otherwise you'll have two
copies of the same movies in the menus.

![Three ways media reaches Kodi on the Pi 5. A: Kodi reads the NAS share over SMB or NFS into its own library. B: Jellyfin, running in Docker on the Pi 5, reads the same NAS files, and Kodi connects to it with Jellyfin for Kodi or JellyCon; Jellyfin also serves phones, laptops and other TVs. C: streaming add-ons from the official Kodi repository. Using A and B for the same files shows every movie twice.](images/media-sources.svg)

## Before you start: organise your files

Kodi's scrapers (and Jellyfin's) match files by name. A predictable layout saves
hours of fixing mismatches:

```
Movies/
  Blade Runner (1982)/
    Blade Runner (1982).mkv
TV Shows/
  The Expanse/
    Season 01/
      The Expanse S01E01.mkv
Music/
  Artist/
    Album (Year)/
      01 - Track.flac
```

Keep movies and TV shows in **separate top-level folders**. Each folder gets
its own content type.

---

## A. NAS / network shares

### A1. Prepare the share on the NAS

- Create a read-only user (e.g. `kodi`) on the NAS with access to the media shares.
- **NFS** is the most efficient for Kodi on Linux (no auth overhead). Allow the
  Pi 5's IP (`192.168.1.3`) read access to the export.
- **SMB** is easier to set up and works fine. Use SMB2 or SMB3. Disable SMB1 on
  the NAS.

### A2. Tell Kodi about SMB minimum version (SMB only)

*Settings → Services → SMB client*

- **Minimum protocol version:** `SMBv2`
- **Maximum protocol version:** `SMBv3`

### A3. Add the source

1. Main menu → **Movies** → *Enter files section* → **Add videos…**
2. **Browse** → *Add network location…*
   - Protocol: **Network File System (NFS)** or **Windows network (SMB)**
   - Server name: `192.168.1.4` (or `nas`)
   - Shared folder: e.g. `/volume1/media/Movies` (NFS) or `media/Movies` (SMB)
   - Username/password: the `kodi` user (SMB only)
3. Select the new location → **OK**. Name the source "Movies".
4. **Set content:** *This directory contains* → **Movies**.
   - Information provider: **The Movie Database Python** (default).
   - Enable *Movies are in separate folders that match the movie title* if you
     used the layout above.
5. Let it scan. Repeat for **TV Shows** (content: *TV shows*) and **Music**.

### A4. Keep the library fresh

*Settings → Media → Library*

- **Update library on startup:** on.
- Or install the **Library Auto Update** add-on (official Kodi repository →
  *Program add-ons*) to scan on a schedule.

---

## B. Self-hosted media server

This guide runs **Jellyfin** in Docker on the Pi 5 itself. Server setup is in
[05 · Docker](05-docker-pi5.md#step-4-run-jellyfin). Here we set up the
Kodi **client** side. If you already run Jellyfin, Emby or Plex on another
machine, these steps are the same. Point them at that machine instead.

### B1. Jellyfin for Kodi

There are two ways to use it:

| Add-on | What it does | Choose it if |
|---|---|---|
| **Jellyfin for Kodi** | Syncs the Jellyfin library into Kodi's own library and skins | You want Kodi's normal menus, with watched status synced to Jellyfin |
| **JellyCon** | Browses Jellyfin live from an add-on menu, no sync | You want lighter setup and several users/profiles |

Install (example: Jellyfin for Kodi):

1. *Settings → System → Add-ons* → enable **Unknown sources** (accept the warning).
   Only install from repositories you trust.
2. *Settings → File manager → Add source* → enter the URL
   `https://kodi.jellyfin.org` → name it `jellyfin`.
3. *Settings → Add-ons → Install from zip file* → `jellyfin` →
   `repository.jellyfin.kodi.zip`.
4. *Install from repository* → **Kodi Jellyfin Add-ons** → *Video add-ons* →
   **Jellyfin** (or **JellyCon**).
5. Launch it. It discovers the server on the LAN, or you can enter
   `http://192.168.1.3:8096`. Sign in, then choose which libraries to sync.

Check the current repository URL on the
[Jellyfin Kodi client docs](https://jellyfin.org/docs/general/clients/kodi/)
if the one above doesn't load.

### B2. If you use Plex or Emby instead

- **Emby:** the *Emby for Kodi* add-on from Emby's own repository.
- **Plex:** Plex discontinued its official Kodi add-on. The community
  **PM4K (Plex for Kodi)** add-on is the usual replacement.

---

## C. Streaming add-ons

Stick to the **official Kodi repository** and well-known legitimate add-ons.
"Builds" and add-ons that offer free premium content are usually piracy,
often carry malware, and break all the time.

### C1. Inputstream components (needed for most streaming)

*Settings → Add-ons → My add-ons → VideoPlayer InputStream*

- Enable **InputStream Adaptive**.
- Enable **InputStream Helper** (from *Install from repository → Kodi Add-on
  repository → Program add-ons*, if not already present). It downloads the
  Widevine DRM component on first use for services that need it.

### C2. Examples of legitimate add-ons

| Add-on | Where | Notes |
|---|---|---|
| **YouTube** | Official repo → Video add-ons | Needs your own free Google API keys, and then lets you **sign in**: see [C5](#c5-youtube-with-sign-in-official-add-on). For a no-keys alternative, see [C4 · Grayjay](#c4-grayjay-youtube-and-more-without-api-keys-experimental). |
| **Twitch**, **Vimeo**, **SoundCloud**, podcasts | Official repo | No DRM, work out of the box |
| Your country's public broadcaster(s) | Official repo / broadcaster's own repo | Many are free and legal |
| **Netflix**, **Amazon VOD** | Third-party repos (e.g. CastagnaIT for Netflix) | Unofficial but use your own paid account. DRM limits resolution on Linux. Expect occasional breakage. |

Install: *Settings → Add-ons → Install from repository → Kodi Add-on
repository → Video add-ons*.

### C3. Pi-hole interactions

If a streaming add-on fails with network errors, open the Pi-hole Query Log,
filter by `192.168.1.3`, and look for blocked domains at that moment. Allow the
ones the service needs. See [01 · Step 7](01-pi-zero-pihole.md#step-7-tune-it-for-a-media-household).

### C4. Grayjay: YouTube and more without API keys (experimental)

[Grayjay](https://grayjay.app) (by FUTO) is a phone/desktop app that follows
creators across YouTube, PeerTube, Twitch, Odysee and more through signed
"source plugins". Grayjay itself can't run on LibreELEC or cast to Kodi. The
third-party add-on [grayjay-kodi](https://github.com/alnav3/grayjay-kodi)
(`plugin.video.grayjay`) runs the same source plugins inside Kodi, and its
YouTube support needs **no Google API keys**.

> **Know what you're installing.** grayjay-kodi is an experimental
> one-person project. It isn't in any Kodi repository and doesn't update
> itself. In our tests, PeerTube and YouTube work, while Rumble and Odysee
> don't (yet). Its Grayjay *sources* are signature-checked and update
> automatically. Tested with grayjay-kodi commit `7181be4` (v0.2.0) on
> LibreELEC 12.2 / Kodi 21.

**Why it needs two fixes on the Pi 5:** the add-on only includes its
JavaScript engine for 32-bit ARM. The Pi 5 runs 64-bit LibreELEC, where that
engine doesn't load. The add-on falls back to a basic engine that can't run
real Grayjay sources. The fix is to add the official 64-bit `qjs` program from
[quickjs-ng](https://github.com/quickjs-ng/quickjs), which the add-on supports
but doesn't include. A one-line fix to the add-on is also needed: newer `qjs`
versions renamed their built-in modules. A fourth fix is needed for sound
on YouTube: since the YouTube source's update of December 2026 its videos
come as separate video and audio tracks under names the add-on took for
complete streams, so it played the 1080p video alone, silent; the patch
sends those through its DASH manifest (video plus audio). Two more patches
are optional: one shows video thumbnails uncropped in wide views and
home-screen rows, the other adds the "play newest upload" action used by
YouTube in Live TV ([D4](#d4-your-youtube-channels-in-live-tv)).

#### Install

On your computer, in the folder that contains this repository (`home_setup`):

```bash
git clone https://github.com/alnav3/grayjay-kodi
cd grayjay-kodi

# 1. The 64-bit engine (quickjs-ng v0.18.0, static build, no dependencies)
curl -LO https://github.com/quickjs-ng/quickjs/releases/download/v0.18.0/qjs-linux-aarch64
sha256sum qjs-linux-aarch64
# expect 2c005c7171424a598d31c53c8dc4a0ae2e4958eb6fbb37908c885a307c78187c
install -Dm755 qjs-linux-aarch64 resources/lib/engine/vendor_native/aarch64/bin/qjs
rm qjs-linux-aarch64

# 2. The patches: engine fix and YouTube sound (required), wide thumbnails and play-latest (optional)
git apply ../home_setup/scripts/patches/grayjay-kodi-*.patch

# 3. Package it under the add-on's ID and copy it to the Pi
cd ..
tar -czf grayjay.tgz --exclude=.git --exclude=tests --exclude=tools \
  --transform 's|^grayjay-kodi|plugin.video.grayjay|' grayjay-kodi
scp grayjay.tgz root@192.168.1.3:/storage/
ssh root@192.168.1.3 'cd /storage/.kodi/addons && tar -xzf /storage/grayjay.tgz \
  && rm /storage/grayjay.tgz && kodi-send --action=UpdateLocalAddons'
```

If `git apply` complains, the add-on has changed since this was written.
Check whether upstream already fixed the engine imports
(`resources/lib/engine/qjs_driver.js` should import `qjs:os` / `qjs:std`).

Then on the TV: *Settings → Add-ons → My add-ons → Video add-ons →
**Grayjay** → **Enable***.

#### Add the YouTube source

1. Open **Grayjay** → **Add source** → pick **Youtube** from the official list.
   (PeerTube, Twitch, SoundCloud and others are in the same list.)
2. Subscribe to channels from any video's context menu (long-press OK, or
   **C**) → **Subscribe**, or copy them from the Grayjay app (below). The
   **Subscriptions** feed gathers the newest videos from every channel you
   follow, across all sources.
3. Optional: *Grayjay → Settings → Playback → Maximum video quality*: 1080p
   is a good choice on Wi-Fi.

To put YouTube rows on the home screen, see
[02 · Step 10](02-pi5-libreelec.md#step-10-optional-a-nicer-home-screen-with-arctic-fuse-2).

#### Bring your subscriptions from the Grayjay app

Grayjay has no accounts, and the add-on can't sign in to YouTube. That's why
its YouTube home page shows generic "Top Stories" with a *"Login for a normal
YouTube home"* notice. What makes it yours is your **subscriptions**. If you
already follow channels in the Grayjay app on your phone or computer, pair
the TV with it and they're copied over your home network:

```bash
scripts/grayjay/pair-grayjay.sh 192.168.1.3
```

The script turns on the add-on's sync and shows a **QR code on the TV**. In
the app, open *Settings → Sync*, turn sync on, add a device, and scan it. It
needs SSH key access to the Pi and `qrencode` on your computer; details in
[`scripts/grayjay/`](../../scripts/grayjay/README.md#pair-with-the-grayjay-app).

> The add-on implements only part of Grayjay's sync (subscriptions and
> groups, home network only). If pairing works but nothing arrives,
> subscribe on the TV instead.

#### Optional: show it as "YouTube"

If you only use Grayjay for YouTube, you can make it look like YouTube
everywhere (apps list, favourites, rows). **Skip this if you use the official
YouTube add-on with sign-in ([C5](#c5-youtube-with-sign-in-official-add-on))**,
or you'd have two "YouTube" apps. This only changes the copy on your Pi:

```bash
ssh root@192.168.1.3 '
  GJ=/storage/.kodi/addons/plugin.video.grayjay
  systemctl stop kodi
  cp $GJ/addon.xml $GJ/addon.xml.orig; cp $GJ/resources/icon.png $GJ/resources/icon.png.grayjay
  sed -i "s/name=\"Grayjay\"/name=\"YouTube\"/" $GJ/addon.xml
  cp /storage/.kodi/addons/plugin.video.youtube/resources/media/icon.png $GJ/resources/icon.png
  systemctl start kodi'
```

The icon is copied from the official YouTube add-on. If it's installed but
not set up with API keys, **disable** it (*My add-ons → Video add-ons →
YouTube → Disable*) so there aren't two "YouTube" apps. Don't uninstall it
while favourites use its icon file.

> **Old Grayjay logo still showing?** Kodi caches images by file path. Point
> favourites at the YouTube add-on's icon
> (`/storage/.kodi/addons/plugin.video.youtube/resources/media/icon.png`)
> instead of Grayjay's, or clear the cached copy:
> `sqlite3 /storage/.kodi/userdata/Database/Textures13.db "DELETE FROM texture WHERE url LIKE '%plugin.video.grayjay%icon.png%';"`
> while Kodi is stopped.

> **Updating grayjay-kodi:** repeat the install steps with a fresh clone.
> They overwrite the old version and keep your sources and subscriptions,
> which live in `/storage/.kodi/userdata/addon_data/plugin.video.grayjay/`.
> The rename and icon swap above are undone by an update; redo them.
>
> **Undo the rename** (e.g. when switching to C5): with Kodi stopped,
> `sed -i "s/name=\"YouTube\"/name=\"Grayjay\"/" $GJ/addon.xml` and
> `cp $GJ/resources/icon.png.grayjay $GJ/resources/icon.png`, then clear the
> cached icon with the `sqlite3` command above.

### C5. YouTube with sign-in (official add-on)

Grayjay can't sign in to YouTube, so it never shows *your* home page. The
official **YouTube** add-on can. Signing in gives you your recommendations,
subscriptions, Watch Later, playlists and (optionally) history shared with
your other devices. You approve the TV from your phone, so your password
never goes to the Pi.

The catch: it needs **your own free Google API keys**. Without them it says
*"Invalid or disabled client"*. Setting them up takes about 15 minutes, once.

You can use both: the official add-on as "YouTube", and Grayjay under its own
name for the YouTube channels in Live TV ([D4](#d4-your-youtube-channels-in-live-tv)).
Don't rename Grayjay to "YouTube" in that case.

#### 1. Create your API keys

At [console.cloud.google.com](https://console.cloud.google.com), signed in
with the Google account you'll use on the TV:

1. **Create a project** (e.g. `Kodi TV`). Under *APIs & Services → Library*,
   enable the **YouTube Data API v3**.
2. **OAuth consent screen:** user type *External*; fill in the app name and
   your email. Then **publish the app** (*In production*). Left in *Testing*,
   Google signs the TV out every 7 days.
3. **Credentials → Create credentials:**
   - an **API key**;
   - an **OAuth client ID** of type **TVs and Limited Input devices**. This
     gives you a **client ID** and a **client secret**.

Keep the three values private: they work like passwords for your Google
project. If your address is a Google Workspace account, check that its admin
allows YouTube and third-party apps.

#### 2. Enter the keys on the TV

1. *Settings → Add-ons → My add-ons → Video add-ons → YouTube → **Enable***
   (if it's disabled).
2. Easiest: paste the keys from your computer's browser through the
   add-on's own page. In the add-on's settings (*YouTube → Configure*):
   - *API → **Enable API configuration page***: on
   - *Advanced → HTTP Server → **Select listen IP***: `0.0.0.0` (all)
   - *Advanced → HTTP Server → **IP whitelist***: your computer's IP, e.g.
     `192.168.1.20`

   Then open `http://192.168.1.3:50152/youtube/api` on the computer, paste
   the API key, client ID and client secret, and save.
3. Or type them with the remote under *Configure → API* (**API Key**, **API
   Id**, **API Secret**).

#### 3. Sign in

Open **YouTube** on the TV → **Sign In**. It shows a code: go to
[google.com/device](https://www.google.com/device) on your phone, enter it,
and sign in. Google warns that the app *"isn't verified"*: that's expected
for your own keys, so continue. The add-on may ask you to approve twice.

Optional: *Configure → Advanced → **Update playback history on Youtube***
sends what you watch on the TV to your YouTube history.

> **Signed in, but Subscriptions and Recommendations stay empty?** If the
> sign-in happened before your keys were entered, the add-on only signs in
> its built-in TV client, and Kodi's log says *"User is partially logged
> in"* and *"Request skipped: Invalid or disabled client"*. Enter your keys
> (step 2), then sign in again: new keys sign the add-on out by themselves.
> (Those failing rows also send a stray **Back** at start-up, which is why
> Back on Home is set to do nothing: [02](02-pi5-libreelec.md#start-up-the-side-menu-on-home-options-closed).)

#### 4. Close the key page again

Once you're signed in, set **Enable API configuration page** off and **Select
listen IP** back to `127.0.0.1`, so nothing else on your network can reach
the add-on.

<details>
<summary>Advanced: the same settings over SSH</summary>

With Kodi stopped (it rewrites its settings files on exit), add these lines
before `</settings>` in
`/storage/.kodi/userdata/addon_data/plugin.video.youtube/settings.xml`,
replacing any existing lines with the same `id`:

```xml
<setting id="youtube.api.config.page">true</setting>
<setting id="kodion.http.listen">0.0.0.0</setting>
<setting id="kodion.http.ip.whitelist">192.168.1.20</setting>
```

The keys themselves end up in `api_keys.json` in the same folder. To close
the page afterwards, set the first two back to `false` and `127.0.0.1`.
</details>

Folder paths for home-screen rows and favourites (used in
[02 · Step 10](02-pi5-libreelec.md#step-10-optional-a-nicer-home-screen-with-arctic-fuse-2)):

| What | Path |
|---|---|
| The add-on's main menu | `plugin://plugin.video.youtube/` |
| Recommendations (needs sign-in) | `plugin://plugin.video.youtube/special/recommendations/` |
| My Subscriptions (needs sign-in) | `plugin://plugin.video.youtube/special/my_subscriptions/` |
| History (on the TV, with resume points) | `plugin://plugin.video.youtube/kodion/playback_history/` |

> Your keys come with a free daily allowance of YouTube requests. One
> household rarely runs out; if it does, browsing stops working until the
> next day (Pacific time).

---

## D. Live TV with IPTV Simple Client

**IPTV Simple Client** turns an M3U playlist (a list of TV channel streams)
into Kodi's **TV** section: a channel list, a TV guide, and channel switching
from the remote. Use your TV or IPTV provider's playlist if your subscription
includes one. For testing, the free [iptv-org](https://github.com/iptv-org/iptv)
list collects publicly available channels by country.

### D1. Install and add a playlist

1. *Settings → Add-ons → Install from repository → LibreELEC Add-ons → PVR
   clients → **PVR IPTV Simple Client***. It also installs the inputstream
   add-ons it needs.
2. *My add-ons → PVR clients → PVR IPTV Simple Client → **Configure** →
   General*:
   - **Location:** *Remote path (Internet address)*
   - **M3U playlist URL:** your provider's link, or for testing
     `https://iptv-org.github.io/iptv/countries/us.m3u` (about 1,500 US
     channels).
3. Press **OK** and restart Kodi (*Power → Reboot*). Channels appear under
   **TV → Channels**.

> **Stuck on "PVR manager is starting up: 0%"?** No playlist is configured
> yet, or it can't be downloaded. Add the URL as above and restart.
>
> **"Installation failed" for the add-on?** The Pi probably can't reach the
> internet. A common cause: its Ethernet cable goes to a computer instead of
> the router, so traffic goes down a link with no internet even though Wi-Fi
> works. Unplug it or move it to the router.

Free lists like iptv-org are collected by volunteers: some channels are
always offline or blocked by region. If one doesn't play, try another.

### D2. TV guide (EPG)

The TV guide needs a second file, an **XMLTV guide**, whose channel IDs match
the playlist's `tvg-id`s. Providers usually give you a guide URL. Add it under
*Configure → EPG → XMLTV URL* and restart Kodi.

The iptv-org lists have **no guide**, and their channel IDs don't match any
free guide, so the TV guide stays empty. This repository includes a small
script that fixes this:
[`scripts/iptv-guide/`](../../scripts/iptv-guide/README.md).

- It downloads the iptv-org playlist and four free guides (Pluto TV, Samsung
  TV Plus, Roku, EPGTalk). It matches Pluto TV channels exactly, by the
  channel ID in the stream URL, and the others by name.
- It writes a corrected playlist and one merged guide to `/storage/iptv/` on
  the Pi.
- A systemd timer re-runs it every day at 04:30.
- On the US list, about **470 of 1,500 channels (31%)** get a guide. The
  rest are mostly small local stations that no free guide covers.
- It also adds **all of Pluto TV** (about 280 more channels, each with its
  guide, grouped by Pluto's categories such as *Reality* or *True Crime*),
  and repairs iptv-org's outdated Pluto links: see
  [All of Pluto TV](../../scripts/iptv-guide/README.md#all-of-pluto-tv---pluto-all).

**Set it up:**

1. Copy the script and timer to the Pi and run it once. The commands are in
   [the script's README](../../scripts/iptv-guide/README.md#install-on-the-pi)
   (about one minute).
2. Point IPTV Simple Client at the two local files: *Configure*:
   - **General → Location:** *Local path (include local network)*
   - **General → M3U playlist path:** `/storage/iptv/playlist.m3u`
   - **General → Refresh mode:** *Once per day*, **Refresh hour:** `5`
     (after the 04:30 rebuild)
   - **EPG → Location:** *Local path (include local network)*
   - **EPG → XMLTV path:** `/storage/iptv/guide.xml.gz`
3. Restart Kodi. The log should show something like
   `LoadEPG - EPG Loaded` with `Loaded '471' EPG channels`.

Kodi may rebuild its channel list once after this, because the channel IDs
change. Set up the groups and favourites in D3 afterwards.

**One click to watch:** by default, selecting a programme in the guide opens
an info box. *Settings → PVR & Live TV → Guide → **Default select action** →
Switch to channel* makes one click start the channel. Choose *"Smart select"*
instead if you'd rather get the info box for programmes that haven't started
yet.

> For a reminder or the programme info, use the context menu (long-press OK,
> or **C**) on a programme → **Set reminder** / **Information**. IPTV Simple
> Client can't **record**.

### D3. Organise the channels

With hundreds of channels, a short list of the ones you watch helps:

- **Favourites by category (this setup):** list the channels you watch in
  `/storage/iptv/favourites.json`, by category. The guide builder puts them
  in groups like **★ Sports** and **★ Entertainment**, as channels 1, 2, 3…
  in your order, and they become rows on the **Home** tab
  ([02 · Step 10](02-pi5-libreelec.md#the-home-tab)). Details:
  [`scripts/iptv-guide/`](../../scripts/iptv-guide/README.md#favourite-channel-groups-optional).
  Take out channels that stop working, so the rows stay clean.
- **Favourites group by hand:** *TV → Channels*, press **Left** to open the
  side menu → **Group manager** → **Add group** (e.g. `Favourites`) → add
  channels. Switch groups from the same side menu. A group can also be a
  home-screen row ([02 · Step 10](02-pi5-libreelec.md#step-10-optional-a-nicer-home-screen-with-arctic-fuse-2)).
- **Single channels on the home screen:** context menu (long-press OK, or
  **C**) on a channel → **Add to favourites**.
- **Hide clutter:** context menu → **Hide channel**, or hide whole groups in
  the Group manager.

### D4. Your YouTube channels in Live TV

With Grayjay set up ([C4](#c4-grayjay-youtube-and-more-without-api-keys-experimental)),
every YouTube channel you follow can also be a TV channel, in a **YouTube**
group next to the others:

- The guide shows each channel's **newest upload** as what's on now (title,
  description, thumbnail). Shorts are left out.
- Selecting the channel plays that video as a normal video, with a seek bar,
  resume points and watch history.
- It updates every 15 minutes.

[`scripts/grayjay/`](../../scripts/grayjay/README.md#youtube-channels-in-live-tv)
does this. A script on the Pi reads Grayjay's subscriptions and gets each
channel's newest upload from YouTube's public RSS feeds (no API key). A second
IPTV Simple Client configuration reads the result.

**Set it up:**

1. Install grayjay-kodi **with the play-latest patch** (all four patches in
   C4).
2. Copy the script and its timer (every 15 minutes) to the Pi and run it once:
   [install commands](../../scripts/grayjay/README.md#install-on-the-pi).
3. Add a second IPTV Simple Client configuration: *My add-ons → PVR clients →
   PVR IPTV Simple Client → Configure → **Add add-on configuration***:
   - **General → Instance name:** `YouTube (Grayjay)`
   - **General → Location:** *Local path (include local network)*
   - **General → M3U playlist path:** `/storage/iptv/youtube.m3u`
   - **General → Refresh mode:** *Repeated refresh*, **Refresh interval:** `15`
   - **EPG → Location:** *Local path (include local network)*
   - **EPG → XMLTV path:** `/storage/iptv/youtube-guide.xml`
4. Restart Kodi. *TV → Channels*, press **Left** → group **YouTube**.

New subscriptions appear within about 30 minutes, or straight away after a
rebuild (`systemctl start youtube-guide.service`) and a Kodi restart. Starting
a video takes 10–20 seconds while Grayjay loads it.

### D5. Live channels from YouTube (Panamá, cartoon channels)

Many broadcasters stream live on their **own YouTube channels**: newscasts,
matches and events, and some kids' channels run non-stop episode marathons.
The same setup as D4 turns them into Live TV channels that play whatever is
live right now. Because these are the broadcasters' official channels,
nothing is unofficial, and nothing is blocked by country.

| Group | Channel | What it plays |
|---|---|---|
| **Panamá** | Telemetro, RPC Deportes, TVN, TVN Noticias, TVMax, ECO TV, SERTV | Each station's YouTube live stream (newscasts, LPF matches, national events). When it isn't live, its latest broadcast. |
| **Cartoons** | **Phineas and Ferb TV** | Disney Channel Animation's live *Phineas and Ferb* full-episode marathon. When none is running, its newest Phineas and Ferb video. |
| **Cartoons** | **Gravity Falls TV** | The same channel's live *Gravity Falls* marathon (`"match": "Gravity Falls"`). |
| **Cartoons** | **Bluey TV** | Disney Jr.'s live *Bluey* full-episode marathon (`@disneyjr`, `"match": "Bluey"`). |
| **Cartoons** | **Miraculous Ladybug TV** | Disney Channel Animation's 24/7 *Miraculous: Tales of Ladybug and Cat Noir* marathon (`"match": "Miraculous"`). |
| **Cartoons** | **Big City Greens TV** | Disney Channel Animation's live *Big City Greens* full-episode marathon (`"match": "Big City Greens"`). |
| **Cartoons** | **PAW Patrol TV** | PAW Patrol Official & Friends' non-stop episode streams (`@PAWPatrolOfficial`, `"match": "PAW Patrol"`, which leaves out its *Rubble & Crew* streams). |
| **Cartoons** | **Foster's Home TV** | The *Foster's Home for Imaginary Friends* channel's live full-episode marathon (`@FostersHome4ImaginaryFriends`). Otherwise its newest full episode. |
| **Cartoons** | **Adventure Time TV** | Cartoon Network's *Adventure Time* channel's live episode streams (`@AdventureTime`). |
| **Cartoons** | **Regular Show TV** | Cartoon Network's *Regular Show* channel's live marathons (`@RegularShowCN`). |
| **Cartoons** | **Dexter's Lab TV** | The official *Dexter's Laboratory* channel's live full-episode marathon (`@Official_DextersLaboratory`). |
| **Cartoons** | **Powerpuff Girls TV** | The *Powerpuff Girls* channel's streams and uploads of the original 1998 series (`@ThePowerpuffGirls`, `"match": "Classic"`, which leaves out the 2016 reboot). |
| **Cartoons** | **We Bare Bears TV** | The *We Bare Bears* channel's live marathons (`@WeBareBearsOfficial`, `"match": "We Bare Bears"`, which leaves out *We Baby Bears*). |
| **Cartoons** | **Cow and Chicken TV** | Cartoon Cartoons' newest *Cow and Chicken* full episode (`@CartoonCartoons_Official`, `"match": "Cow and Chicken"`). There's no live *Cow and Chicken* marathon, so this plays one episode, not a stream. |
| **Cartoons** | **Smiling Friends TV** | A *Smiling Friends* video from Adult Swim (`@adultswim`, `"match": "Smiling Friends"`). There's no live stream and no full episodes on YouTube, only clips and compilations. **Adult show (TV-MA).** |

The guide shows **🔴 EN VIVO: …** (or **🔴 LIVE: …**) when a channel is on
air. When you select a channel, it checks again, so a stream that started
after the last 15-minute update still plays live.

**Set it up** (after D4):

1. Copy the channel list to the Pi:
   ```bash
   scp scripts/grayjay/youtube-channels.example.json root@192.168.1.3:/storage/iptv/youtube-channels.json
   ssh root@192.168.1.3 systemctl start youtube-guide.service
   ```
2. Install the official **YouTube** add-on and leave it enabled
   ([C5](#c5-youtube-with-sign-in-official-add-on)). It plays the live
   streams, even before you add API keys. Grayjay can't open some of them,
   such as Disney's marathons.
3. Restart Kodi. The groups **Panamá** and **Cartoons** appear in *TV →
   Channels* (press **Left** for the groups).

**How a channel picks its stream:** each entry in `youtube-channels.json`
names a YouTube channel. Normally the Live TV channel plays whatever that
YouTube channel has live. Disney Channel Animation runs several marathons at
once (Phineas and Ferb, Gravity Falls, Big City Greens, Miraculous…), so
Phineas and Ferb TV also has `"match": "Phineas"`, which picks the live stream
with *Phineas* in its title:

```json
{"name": "Cartoons", "live_label": "LIVE", "channels": [
  {"name": "Phineas and Ferb TV",
   "url": "https://www.youtube.com/@disneychannelanimation",
   "match": "Phineas"}
]}
```

The same pattern gives you more channels: Gravity Falls TV is the same entry
with `"match": "Gravity Falls"`, and Bluey TV uses `@disneyjr` with
`"match": "Bluey"`. Any official channel's *Live* tab works: open it on
YouTube, see which marathons are running, and match a word from the title.
A show with its own channel (Adventure Time, Regular Show, Dexter's
Laboratory…) needs no `match`: the channel's own live stream is the marathon. Details:
[`scripts/grayjay/`](../../scripts/grayjay/README.md#broadcasters-live-streams-eg-panamá).

> **Good to know**
> - A channel is only "live" while its YouTube stream runs. Newscasts and
>   matches have schedules; Disney's marathons run for days or weeks, then
>   get replaced by new ones, which `match` finds automatically.
> - Starting a live channel takes about 30–40 seconds (it looks up the live
>   stream first).
> - Don't put emoji such as flags in group names: Kodi garbles them.

---

## E. Free movies (Internet Archive, Pluto TV)

The Movies library starts out empty without a NAS. A script on the Pi fills it
with about 430 free, legal movies in four genres (family and animation;
horror and sci-fi; noir, crime and thrillers; comedy and silent films):

| Source | What | Ads |
|---|---|---|
| **Internet Archive** | About 180 public-domain classics: Night of the Living Dead, His Girl Friday, House on Haunted Hill, Metropolis, The General, Detour, Carnival of Souls | No |
| **Pluto TV** | 250 of Pluto's free on-demand movies, old and new: The Matrix, GoodFellas, Clue, Annie Hall, Arrival, Airplane! (US only) | Yes |

They look like any library movie, with posters, plots and cast, tagged
*Internet Archive* or *Pluto TV*.

- **Internet Archive, public domain only:** the list comes from Wikidata's
  public-domain films, not from archive.org's uploads (many of those aren't
  free to share). Films are ranked by how often they're watched on
  archive.org, and each one uses its best copy that streams smoothly (most
  480p, some 720p/1080p). They play straight from archive.org.
- **Pluto TV, the popular ones:** Pluto's own *Most Popular*, *Trending*,
  *Staff Picks* and *Award-Winning* rows first. Films the Internet Archive
  has are skipped (no ads there). A small add-on, *Pluto TV Movies*
  (`plugin.video.plutovod`), gets a fresh stream link when you press play,
  because Pluto's links expire. It isn't an official Pluto add-on (Pluto has
  none for Kodi): it talks to Pluto the way Pluto's web app does, so it can
  break if Pluto changes that. During Pluto's ad breaks the
  [Ad Break Badge](../../scripts/kodi-addons/README.md#ad-break-badge) puts a
  yellow **AD** on what's playing.
- **Daily refresh** (05:15): Pluto's catalogue changes monthly, so a few
  Pluto movies come and go each week. Movies stay while they're available,
  so watched status and resume points survive.

Setup: copy the script, its timer and the add-on to the Pi, then add
`/storage/movies/` as a **Movies** source (*Videos → Files → Add videos…*,
content **Movies**, The Movie Database Python, **Scan recursively** on).
Steps, settings (genres, how many from each source, titles to leave out) and
commands are in [`scripts/free-movies/`](../../scripts/free-movies/README.md).

---

← [02 · LibreELEC](02-pi5-libreelec.md) · Next: [04 · RetroPlayer and controllers →](04-retroplay-controllers.md)

## F. Music: free radio by genre

The **Music** item of the side menu has a row per genre, each a set of free
internet radio stations, checked daily:

| Row | Stations (examples) |
|---|---|
| Chill & Vibes | SomaFM Groove Salad, Lofi 24/7, Smooth Chill |
| EDM | Intense Radio, Dance Wave!, Los 40 Dance |
| IDM | SomaFM cliqhop idm, Boards of Canada 24/7, Sprawl FM Code |
| Jazz (Bebop) | KJazz Bebop Channel, Ella Radio Bebop, Radio Caprice Hard Bop |
| Prog Rock | Radio Caprice Progressive Rock, Progressive Rock AZUSA |
| Punk & Hardcore | Radio Caprice Punk & Post-Hardcore, Big R 80s Punk Rock |
| Latino | Radio Panamericana, Olímpica Stereo Medellín, Loca FM Urban |
| Panamá Radio | NSR Live, Wakala Radio, Original Stereo 90.7 |
| Plena mixes | Panamanian DJs' newest plena mix on YouTube (Dj Nova 507, DJ Tule…) |

The stations are Kodi **radio channels** from a third IPTV Simple Client
playlist, so they're also under Kodi's *Radio*, one group per genre, and
the song playing shows on screen and on the web remote. A small script on
the Pi checks every station daily and drops the ones that stop playing.
Setup, the full list and how to change it:
[`scripts/radio/`](../../scripts/radio/README.md).
