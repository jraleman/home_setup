# 02 · LibreELEC on the Raspberry Pi 5

Goal: the Pi 5 boots straight into Kodi on the TV. It's controllable with the TV
remote and a phone, and set up for good picture and sound.

[LibreELEC](https://libreelec.tv) ("Just enough OS for Kodi") is a minimal,
appliance-style Linux. The root filesystem is read-only, and everything you
change lives under `/storage`.

## Step 1: Assemble the hardware

![Raspberry Pi 5 seen from above, numbered to match the list below: (1) the Active Cooler over the middle of the board; (2) the PCIe ribbon connector on the left edge, for an optional M.2 HAT; (3) Ethernet in the bottom-right corner; (4) HDMI0, the micro-HDMI port next to the USB-C port, goes to the TV; (5) USB-C power in the bottom-left corner, plugged in last. HDMI1 isn't needed, and the microSD slot is under the left edge.](images/pi5-ports.svg)

1. Fit the **Active Cooler** (or the case with the fan) before anything else.
2. (Optional) Fit the M.2 HAT and NVMe SSD if you're using one.
3. Connect **Ethernet**.
4. Connect the TV/AV receiver to **HDMI0**, the micro-HDMI port closest to the USB-C power port.
5. Don't plug in power yet.

## Step 2: Flash LibreELEC

Download the **RPi5** image (`LibreELEC-RPi5.aarch64-<version>.img.gz`) from
[libreelec.tv/downloads](https://libreelec.tv/downloads) into `~/Downloads`.
For a checksum check, save the `.sha256` file from the same page next to it.
Then flash the microSD card (or the NVMe drive in a USB enclosure) using
either option below.

> Flashing erases the whole card. Both scripts show you the card and ask you
> to type its name before they write anything. Add `-n` for a dry run.

### Option A: Command line (`dd`)

Works on any Linux computer and needs nothing extra installed.

```bash
scripts/flash-libreelec-dd.sh
```

The script picks the newest LibreELEC RPi5 image in `~/Downloads` and the only
SD/USB card plugged in. It refuses to write to the disk your computer runs from.
It checks the `.sha256` if there is one, unmounts the card, writes it, then
reads the card back to make sure it matches the image. To choose the image or
card yourself, pass `-i <image>` and `-d <device>` (e.g. `-d /dev/mmcblk0`).

To do the same by hand, find the card first. Look for its size, with no
system mount points:

```bash
lsblk -o NAME,SIZE,TRAN,MODEL,MOUNTPOINTS
```

Then write to the **whole card** (`/dev/mmcblk0` or `/dev/sdX`, not a
partition like `mmcblk0p1`):

```bash
sudo umount /dev/mmcblk0p* 2>/dev/null
gunzip -c ~/Downloads/LibreELEC-RPi5.aarch64-*.img.gz \
  | sudo dd of=/dev/mmcblk0 bs=4M conv=fsync status=progress
sync
```

### Option B: Raspberry Pi Imager

```bash
scripts/flash-libreelec-imager.sh
```

The script installs Raspberry Pi Imager if it's missing (pacman, apt or dnf).
If your Imager version has a command-line mode, it writes the card directly.
If not, it opens the Imager window (`-g` always opens the window). In the
window:

1. **Device:** Raspberry Pi 5.
2. **OS:** *Use custom* → the downloaded `.img.gz`, or *Media player OS* →
   **LibreELEC** → the image for **RPi5**.
3. **Storage:** the microSD card (or the NVMe drive in a USB enclosure).
4. Skip OS customisation. LibreELEC has its own first-run wizard.
5. Write.

### Then boot it

Insert the card and connect power. The first boot resizes the storage
partition and reboots on its own.

> **Booting from NVMe:** the Pi 5 bootloader can boot NVMe directly. If it
> doesn't, update the bootloader EEPROM (possible from Raspberry Pi OS or via the
> *Bootloader* option in Raspberry Pi Imager's *Misc utility images*) and set the
> boot order to try NVMe first.

## Step 3: First-run wizard

| Screen | Choose |
|---|---|
| Language / region | Your locale and keyboard layout |
| Hostname | `kodi` |
| Networking | Ethernet connects automatically. Skip Wi-Fi if wired. |
| Sharing & remote access | Enable **SSH** (set a password when asked) and **Samba** |

Then in your router, add a **DHCP reservation** for `kodi` (e.g. `192.168.1.3`)
and reboot the Pi 5. Because the router hands out the Pi-hole as DNS, the Pi 5
is already ad-blocked.

Check SSH access from your computer:

```bash
ssh root@192.168.1.3
```

> Set or change the root password under *Settings → LibreELEC → Services → SSH*
> if you didn't set one during the wizard. Never leave SSH on with a default
> password.

> **Never run `paste` on the Pi.** LibreELEC's `/usr/bin/paste` isn't the
> usual tool that joins lines: it uploads whatever it's given to
> **paste.libreelec.tv, a public pastebin**, for sharing logs on the forum.
> `journalctl … | paste` or `cat file | paste` publishes the output, and a
> `| paste -sd' '` copied from another Linux machine does the same inside an
> `ssh root@… '…'` one-liner. To join lines on the Pi, use `tr '\n' ' '`
> (or awk). Read a command for `paste` before sending it to the Pi. If you do
> want to share a log, look through it first: it can hold addresses, keys and
> names.

## Step 4: Switch Kodi settings to "Expert"

Kodi hides many of the options below until you raise the settings level:

1. Open **Settings** (the gear icon at the top of the home screen's left menu).
2. Open a category such as **System** or **Player**. The level button isn't on
   the main Settings screen, only inside a category.
3. At the bottom of the left-hand menu, find the small gear icon labelled with
   the current level (usually **Standard**).
4. Click it (or press OK on the remote) until it reads **Expert**. Each press
   moves one step: Basic → Standard → Advanced → Expert.

The level applies to every settings page, so you only need to set it once.

## Step 5: Picture settings

*Settings → System → Display*

- **Resolution:** your TV's native resolution (e.g. 3840×2160 or 1920×1080).
  1920×1080 is fine on a 4K TV too: Kodi draws its menus at 1080p either way,
  and 4096×2160 only goes up to 30 Hz. This TV runs 1920×1080 at 60 Hz.
- **Refresh rate:** 60 Hz for the menus (50 Hz in PAL regions if you prefer).
  At 30 Hz the menus and the music visualizers can't pass 30 frames a second.
  Over SSH, Kodi won't take this from JSON-RPC: stop Kodi, set
  `videoscreen.screenmode` (e.g. `0192001080060.00000pstd`) and
  `videoscreen.resolution` in `guisettings.xml`, and start it again.
- **Whitelist** (Expert): add the resolutions/refresh rates your TV supports,
  e.g. 23.976, 24, 25, 29.97, 50, 59.94, 60 Hz.

*Settings → Player → Videos*

- **Adjust display refresh rate:** *On start/stop*. Films then play at 24 Hz
  without judder.
- **Sync playback to display:** leave off unless you notice judder or audio drift.

HDR10/HLG passthrough works on the Pi 5 when the TV supports it. Dolby Vision
isn't supported.

## Step 6: Sound settings

*Settings → System → Audio*

- **Audio output device:** the HDMI output (it names your TV or receiver).
- **Number of channels:** 2.0 for TV speakers, or match your AV receiver (5.1/7.1).
- **Allow passthrough:** turn on if you have an AV receiver/soundbar that decodes
  Dolby/DTS, then enable the formats it supports (AC3, E-AC3, DTS, TrueHD, DTS-HD).

## Step 7: Remote controls

**TV remote via HDMI-CEC (no extra hardware):**

HDMI-CEC lets the TV and the Pi control each other over the HDMI cable. You
can use the TV's own remote in Kodi, and the TV and the Pi switch on and off
together, like a streaming box.

1. **On the TV**, turn on CEC. Brands call it Anynet+ (Samsung), SIMPLINK
   (LG), Bravia Sync (Sony), and so on. Also turn on the option that sends
   the TV's power state to connected devices.
   - **LG:** *Settings → All Settings → General → Devices → HDMI Settings*:
     **SIMPLINK (HDMI-CEC)** on, and **Auto Power Sync** on.
2. **In Kodi**: *Settings → System → Input → Peripherals → CEC Adapter*:

   | Setting | Set to | Effect |
   |---|---|---|
   | Devices to power on during startup | **TV** | The Pi turns the TV on when it boots |
   | Switch source to this device on startup | **On** | The TV switches to the Pi's input |
   | Devices to power off during shutdown | **TV** | *Power → Power off system* turns the TV off too |
   | When the TV is switched off | **Stop playback** | Turning the TV off stops what's playing; videos resume from there next time |
   | Action when switching to another source | **Pause playback** | Switching the TV to another input pauses; coming back resumes |
   | Wake devices when deactivating the screensaver | **On** | Waking from the screensaver also wakes the TV |

   Everything except *When the TV is switched off* is already the default.
   That one defaults to *Suspend*, which the Pi 5 can't do under LibreELEC,
   so whatever was playing keeps streaming to a dark TV.
3. **Test it:** play something and turn the TV off with its remote: playback
   should stop. Turn it back on: the TV remote's arrows, OK and Back should
   work in Kodi.

> No sound, and the TV shows **🚫** when you press volume? That's a TV
> setting, not CEC. The TV is sending sound to an external device. On LG:
> *Settings → Sound → Sound Out → Use TV Speaker*.

### Phones and computers

Kodi can be controlled from any phone or computer on your home network:
remote buttons, typing into search boxes with the phone's keyboard, browsing
Live TV and add-ons, sending a YouTube video to the TV, and casting photos,
music and videos to it.

**1. Turn it on in Kodi**, under *Settings → Services*:

| Where | Setting | Set to | Why |
|---|---|---|---|
| General | **Device name** | `Living Room TV` | The name phones show when they find the TV |
| General | **Announce services to other systems** | On (default) | Apps find the TV without typing its address (Zeroconf) |
| Control | **Allow remote control via HTTP** | On | The web remote and remote apps (port 8080) |
| Control | **Require authentication** | Your choice (see below) | Username/password for the above |
| Control | **Allow remote control from applications on other systems** | On | Phone apps send buttons and commands (ports 9090 and 9777); the web remote's instant updates and pop-up keyboard (9090) |
| UPnP / DLNA | **Enable UPnP support**, **Allow remote control via UPnP** | On (default) | Casting from phone and computer apps |

Kodi asks for confirmation on several of these ("Anyone who has access to the
web interface will be able to completely control this application…"). Answer
**Yes** with the TV remote.

> **Password or not?** Without one, anyone on your home Wi-Fi can control the
> TV. That's fine if visitors use a guest network; this setup runs without
> one. Either way, **never forward these ports on your router**: they have no
> encryption and aren't meant to be reachable from the Internet.

<details>
<summary>Advanced: set it over SSH</summary>

Changing these through JSON-RPC (`Settings.SetSettingValue`) waits on the
TV's confirmation dialogs, and the last one ("Active connections detected…
stop the event server?") tends to cancel itself when answered remotely. With
Kodi stopped, set them in its settings file instead:

```bash
ssh root@192.168.1.3 '
  G=/storage/.kodi/userdata/guisettings.xml
  systemctl stop kodi && cp $G $G.bak
  for kv in webserver:true webserverauthentication:false esallinterfaces:true; do
    sed -i "s|<setting id=\"services.${kv%%:*}\"[^>]*>[^<]*</setting>|<setting id=\"services.${kv%%:*}\">${kv#*:}</setting>|" $G
  done
  sed -i "s|<setting id=\"services.devicename\"[^>]*>[^<]*</setting>|<setting id=\"services.devicename\">Living Room TV</setting>|" $G
  systemctl start kodi'
```

Check with `netstat -ltn` on the Pi: ports `8080` and `9090` should listen on
`0.0.0.0` (all addresses), not `127.0.0.1`.
</details>

**2. Give the TV a fixed address.** Apps that remember the TV's address
stop working if the router hands out a different one, so reserve
**192.168.1.3** for the Pi in the router (see
[00 · Plan your addresses](00-overview.md#plan-your-addresses)). Apps that find
the TV by name adapt anyway.

**3. Pick an app per device:**

| Device | App | Notes |
|---|---|---|
| **Android** | **Kore, Official Remote for Kodi** (free), or **Yatse** (free, paid extras) | Finds *Living Room TV* on its own. Remote, phone keyboard, Live TV channels and guide, add-ons. |
| **iPhone / iPad** | **Official Kodi Remote** (free) | If it doesn't find the TV, add it by hand: `192.168.1.3`, port `8080`, no username/password (or yours). |
| **Any phone or computer** | A browser: **http://192.168.1.3:8080** | The **Living Room TV web remote** (below). Nothing to install; works on iPhone, Android and computers alike. |

#### The Living Room TV web remote

Kodi's web address shows whichever *web interface* add-on is selected. Kodi's
own, Chorus 2, is a general music-and-library manager; this setup replaces it
with a small phone-first remote made for this TV, in the same navy and rust
theme: [`scripts/kodi-addons/webinterface.livingroom`](../../scripts/kodi-addons/webinterface.livingroom/).

| Part | What it does |
|---|---|
| **Now playing** (on a phone, on the Home tab; on a computer or tablet, always on screen) | Channel or video with artwork, play/pause, stop, and the TV's own volume (−, mute, +, over HDMI, like the TV's remote; the TV can't say its level, so it shows its own volume bar on screen, and Kodi's volume stays at full). Videos show a progress bar, *Ends at…* and back 10 s / forward 30 s. Live TV shows a **Live** badge and the programme's times, and those two buttons become **CH−/CH+**; YouTube live streams show as live too. A radio station shows the song and artist it's playing under its logo, and the two buttons go to the **previous/next station** in its genre; the full player has a **Visualizer** menu for what the TV shows meanwhile (projectM, Shadertoy, Spectrum, Waveform, or *Shuffle*, projectM or Shadertoy on a different look per station; [Visualizer Shuffle](../../scripts/kodi-addons/README.md#visualizer-shuffle)). During an ad break (Pluto TV movies and channels, and other free channels that mark their ads), a yellow **AD** badge sits on the picture, as on the TV's Now playing tile ([Ad Break Badge](../../scripts/kodi-addons/README.md#ad-break-badge)). On a phone, tap it for the full player: drag to seek, a volume slider, subtitles and audio track, what's on next, the queue and the description. When what's playing has subtitles, a **CC** button on the now-playing bar (every tab; orange while they're on) opens the **subtitles** menu straight away; it's in the full player too. It picks the track and sets their **size** (four steps) and **style** (*Classic*, *Yellow*, *Boxed*, *Shadow*, each shown as it'll look), which change on the TV straight away, for everything you watch. |
| **TV power and restart** (⏻, top right) | The button shows whether the TV is on: orange with a green dot when it is, dim when it's off. When the TV is off, tapping it turns the TV on (and over to Kodi) straight away. When it's on, tapping it opens a dialog (its × close button is focused, so nothing happens by accident). The first choice is **Turn off the TV** (stopping what's playing and going back to Kodi's Home, top item, as the TV's own power button now does too); over HDMI-CEC, with the small [TV Power add-on](../../scripts/kodi-addons/README.md#install). Kodi stays on, so the page keeps working while the TV is off. Below it, **Restart the TV box**: **Kodi** (back in about 20 seconds) or the whole **Raspberry Pi** (about a minute), for when Kodi is stuck or slow, or after changing add-ons or the skin. Whatever is playing stops; the page says it's restarting and reconnects by itself. |
| **Home** | A switch on top, like the TV's menu: **Live TV**, **Movies** or **Music**; the page remembers the last one. **Live TV**: Continue watching, the season's row in season (*Christmas*, *Halloween*…: tap a movie to play it on the TV, or a show for its episodes), and the same channel rows as the TV (Entertainment, Cartoons, Sports, Panamá…), with what's on now. **Movies**: In progress, Recently added, then a row of posters per genre (Comedy, Drama, Horror, Anime…; 30 each, shuffled daily, and a *See all* tile for the rest). Tap a poster for its details: year, length, rating, genres, the description and whether it has ads (*Pluto TV · with ads* or *Internet Archive · no ads*), then **Play** (or **Resume from…** and *Play from the start*), or **Add to queue** while a video is on. **Music**: the radio genres and Plena mixes ([`scripts/radio/`](../../scripts/radio/README.md)). Tap ☆ on a station to put it in **Favourites** at the top (kept on that phone). **Play on: TV / This phone**: on *This phone* a station plays on the phone itself, with a bar at the bottom (previous/next station, pause, stop, and small bars that move with the music) and the lock screen's controls; Plena mixes still play on the TV. Switching moves what's playing: the station goes from the TV to the phone or back (if the TV is showing something else, it asks first). The **search** box finds channels, movies and stations at once, by name or genre (*jazz*, *horror*; accents optional: *panama* finds *Panamá*), in a group each. Tap a tile and it plays on the TV; what's on is marked *On now*. |
| **Remote** | **Back**, **Home** and **Options** on top; under them the arrows (hold one to keep going) and OK, or a **swipe pad** instead: swipe to move, tap for OK, hold for Options; then **Info**, **TV guide** and **Channels**; on a phone, the TV's volume under them (−, Mute, +; the rest of the player is on Home). **Type on the TV**: what you type shows up on the TV as you go. When the TV opens its own keyboard (a search box, a sign-in), the phone's keyboard **pops up by itself**. On a computer, the keyboard works too: arrows, Enter, Backspace, Space to pause, + and − for volume, M to mute. |
| **Send** | **Show a message on the TV**, on top, in one of four styles (the picker next to *Show*): *Info* (corner, 10 s), *Heads-up* (corner, 15 s, warning sign), *Urgent* (corner, 30 s, red) or *Full screen* (middle of the TV until someone presses OK). Your last 5 messages are chips under the box: tap one to use it again, its × to remove it, or *Clear* to remove them all. Under it, **Play a link on the TV**: paste a link and it plays, or **Add to queue** while a video is on: YouTube, Twitch, Kick, Instagram, TikTok, X, Facebook, Vimeo, Dailymotion, SoundCloud, or a direct video link. A strip of logos under the box shows which platforms work and lights up the one you pasted ([Play Link](../../scripts/kodi-addons/README.md#play-link)); Spotify plays from the Spotify app instead ([Spotify Connect](../../scripts/kodi-addons/README.md#soundcloud-and-spotify-connect)). Keeps your last 12 links, with their titles or logos, for *Play again*. |

It fits the screen it's on. On a phone the tabs are at the bottom (a rail
down the side when you turn the phone), **Remote**, **Home** and **Send**; the
app opens on Remote (a link to a tab, like `#movies`, opens that one, and a
reload stays put). The player, and the bar for a station playing on the phone
itself, show on Home only, at the top and above the tabs; a tablet gets a
one-row player; on a computer, or a tablet on its side, the player and the
remote stay in a panel beside the rows. It uses Kodi's port 9090 (*Allow remote
control from applications on other systems*, above) to react the moment
something changes and to pop up the keyboard. Without it, it still works and
checks the TV every 2 seconds.

Install it (from the repo's `scripts/kodi-addons` folder on your computer):

```bash
scp -r webinterface.livingroom script.livingroom.power root@192.168.1.3:/storage/.kodi/addons/
ssh root@192.168.1.3 'kodi-send --action=UpdateLocalAddons'
```

Then on the TV, *Settings → Add-ons → My add-ons → Web interface*: open
**Living Room TV remote** and **Enable** it; do the same for *Program
add-ons → **TV Power (CEC)***, for the power button (Kodi leaves add-ons
copied in by hand switched off). Then *Settings → Services → Control → Web interface*:
choose **Living Room TV remote**. Chorus 2 stays installed; pick it there to switch
back.

**Make it an app:** open the address on the phone, then *Share → Add to Home
Screen* (iPhone, Safari) or *⋮ → Add to Home screen* (Android, Chrome). It
gets its own icon and opens full screen. Each tab has its own address
(`…:8080/#remote`, `#send`, and `#movies`, `#music` for Home's Movies and Music) if you want to bookmark one.

> The Live TV rows are listed at the top of its `app.js` (`ROWS`), by the
> channel group's name in Kodi. If you rename or add a group on the TV, edit the
> list and copy the file to the Pi again. The Movies and Music rows follow the
> library and the radio genres by themselves.

#### The living room chat

A little chatroom for everyone in the house, on its own page:
`http://192.168.1.3:8080/addons/webinterface.livingroom.chat/`, or the
speech bubble at the top of the web remote. Each person
picks a name and a critter (cat, fox, frog, panda…), and their messages are
felt patches in that critter's colour. Hold a message to react (or double-tap
for a heart, or reply), type `@` to mention someone, and you see who's typing,
who else has the chat open and who has read the last message. A link in the
chat gets **Play on TV** and **Queue** buttons, and the remote's chat button
shows a dot for new messages. The TV keeps the last 100 messages, so
whoever opens the page later sees the conversation. On the TV, **Options →
Chat** shows it in a panel on the right, with **Join** (QR codes for guests: the
Wi-Fi, if it's set in the add-on's settings, and the chat) and **Clear chat**
to empty it;
new messages never pop up on the TV by themselves. Install and details:
[Chat](../../scripts/kodi-addons/README.md#chat).


**4. Send things to the TV:**

- **A YouTube video from any phone or computer:** in the YouTube app, *Share
  → Copy link*, then paste it in the web remote's **Send** tab.
- **Straight from the YouTube app (Android):** *Share → Kore*. Kore asks the official YouTube add-on
  ([03 · C5](03-media-sources.md#c5-youtube-with-sign-in-official-add-on)) to
  play it, which works even before you add API keys. Yatse does the same.
- **A YouTube video from a computer:** the **Play to Kodi** browser extension
  (Chrome/Firefox) sends the page you're on to the TV.
- **Photos, music and videos stored on a device**, via UPnP/DLNA:
  - Android: **BubbleUPnP** or **Web Video Caster** → *Living Room TV*.
  - Windows: right-click a file → **Cast to Device** → *Living Room TV*.
  - iPhone: a DLNA casting app. Kodi has an AirPlay setting, but on
    LibreELEC it rarely works with current iOS, so don't count on it.

## Step 8: Updates

*Settings → LibreELEC → Updates*

- **Automatic updates:** *Notify* is a good middle ground. You'll see a prompt and
  can choose when to update.
- Stay on the stable channel. Major versions (new Kodi releases) can break add-ons
  until those are updated. Read the release notes before jumping.
- The same page offers to update the Pi 5 **bootloader EEPROM** when a new one is
  available.

## Step 9: Quick sanity checks

- Play a test video. Press `O` on a keyboard (or open the info overlay) to see
  whether it's using hardware decode and how many frames are dropped.
- *Settings → System info → Hardware*: check that the CPU temperature stays
  well below 80 °C under load. Higher than that means the cooler isn't working.
- If a lightning-bolt icon or "undervoltage" warning appears, use the official
  27 W power supply. To check over SSH, `vcgencmd get_throttled` should print
  `throttled=0x0`, and `vcgencmd pmic_read_adc EXT5V_V` about `5.1V`. Details
  in [06 · Power and USB drives](06-maintenance-troubleshooting.md#power-and-usb-drives).

### Lock in your TV's display data (recommended for a fixed setup)

If the Pi boots while the TV is off, on another input, or the HDMI cable is
loose, it finds no screen. Kodi then starts with fallback resolutions (as low
as 720×480) and stays that way until it restarts, even once the TV is back.

When the Pi always stays on the same TV, save that TV's identity data (its
**EDID**: resolutions, refresh rates, audio formats) while it's connected and
on, so the Pi always boots as if it's there:

```bash
ssh root@192.168.1.3 '
  mkdir -p /storage/backup && cp /flash/config.txt /flash/cmdline.txt /storage/backup/
  cat /sys/class/drm/card1-HDMI-A-1/status   # must say "connected"
  getedid create'
```

`getedid` is LibreELEC's own tool. It saves the data to
`/storage/.config/firmware/edid/`, adds `initramfs edid.cpio` to
`config.txt`, and adds `drm.edid_firmware=…` and `video=HDMI-A-1:D` to
`cmdline.txt`. It takes effect at the next reboot.

- **Changed TV, or added an AV receiver or HDMI switch** between the Pi and
  the TV? Run `getedid create` again with the new setup connected and on, or
  undo it with `getedid delete`. (A soundbar on the TV's ARC port doesn't
  count: the Pi still talks to the TV.)
- The Pi still needs the cable seated: this only fixes what Kodi sees at
  boot.

## Step 10 (optional): A nicer home screen with Arctic Fuse 2

The default skin, Estuary, can't show add-on content on the home screen.
[Arctic Fuse 2](https://github.com/jurialmunkey/skin.arctic.fuse.2) (by
jurialmunkey) can. It has a side menu with **rows** (widgets) for each
item, such as YouTube subscriptions, live TV channels or recently added films,
in the style of a streaming service. It runs smoothly on the Pi 5.

It isn't in the official Kodi repository. It comes from its author's own
repository, which then keeps it updated. The same author's **Arctic Horizon
2** is a simpler alternative with a top menu, installed the same way.

### Install

1. *Settings → System → Add-ons*:
   - Turn on **Unknown sources** (needed to install a repository from a zip).
   - Set **Update official add-ons from** to **Any repositories**. Arctic
     Fuse 2 needs newer versions of helper add-ons (Skin Variables, TMDb Helper)
     than the official Kodi repository has. With the default setting, the
     install fails with *"The dependency on … could not be satisfied"*. The
     trade-off: any repository you add can then update add-ons that are also
     in the official repository.
2. *Settings → File manager → Add source*: enter
   `https://jurialmunkey.github.io/repository.jurialmunkey/` and name it
   `jurialmunkey`.
3. *Settings → Add-ons → Install from zip file → jurialmunkey →*
   `repository.jurialmunkey-<version>.zip`.
4. *Install from repository → jurialmunkey Alpha Repository → Look and feel →
   Skin → **Arctic Fuse 2** → Install*. Kodi installs the helper add-ons
   (TMDb Helper, Skin Variables, Texture Maker, fonts) as well.
5. When Kodi asks to switch skin, choose **Yes**. Then press **Yes** again on
   *"Keep this change?"*, or Kodi switches back after about 10 seconds.
   (You can also switch any time: *Settings → Interface → Skin*.)

> Trying several skins? Each installs its own helpers and image packs (often
> 50 to 100 MB each). Uninstall the ones you don't keep. Their helpers
> (Embuary Helper, Skin Shortcuts, image and sound packs, …) stay behind and
> show up as clutter, e.g. in *Video add-ons*, so remove those too if no
> remaining skin needs them. Keep **TMDb Helper**, **Skin Variables** and
> **Texture Maker**: Arctic Fuse 2 needs them. Estuary is built in and always
> stays, as the fallback.

### Prepare your Favourites

The skin's **Options** panel (bottom of the side menu) has a **Favourites**
button. Add what you want there:

- **YouTube**: the official add-on, signed in with your account
  ([03 · C5](03-media-sources.md#c5-youtube-with-sign-in-official-add-on)).
  In *Add-ons → Video add-ons*, highlight **YouTube** and choose *context
  menu (long-press OK, or **C**) → Add to favourites*.
- **IPTV channels**: on any channel, *context menu → Add to favourites*.

### Set up the home menu

This is the menu used in this setup, top to bottom:

| # | Menu item | Rows on the home screen |
|---|---|---|
| 1 | **Home** | Summary (weather and this week near Tempe), Continue watching, the season's row (Christmas, Halloween…), your channels by category, YouTube (see *The Home tab*) |
| 2 | **Live TV** | Channels, Recordings, **Browse** (a *TV guide* tile) |
| 3 | **Games** | Homebrew from [itch.io](../../scripts/itch-games/README.md) ([04 · Step 6](04-retroplay-controllers.md#step-6-itchio-games)), your game sources, **Browse** (*All games* and *itch.io* tiles) |
| 4 | **Movies** | In progress, Top rated, Recently added, Random, **Browse** (an *All movies* tile). About 430 free movies from the Internet Archive and Pluto TV ([03 · E](03-media-sources.md#e-free-movies-internet-archive-pluto-tv)) |
| 5 | **Music** | Free radio by genre: Chill & Vibes, EDM, IDM, Jazz (Bebop), Prog Rock, Punk & Hardcore, Latino, Panamá Radio; then Plena mixes from YouTube and **Browse** (an *All stations* tile) ([03 · F](03-media-sources.md#f-music-free-radio-by-genre)) |

Pressing **OK** on any menu item moves into its rows, like **Right**: no
item opens a screen of its own. The full screens (the TV guide, the Games
screen, the whole movie library, all radio stations) are the one tile in each item's last row,
**Browse** ([below](#ok-moves-into-the-rows)).

There's no Search item: the skin has search built in at the top of the
screen.

The default menu is *Discover, Movies, TV Shows, Music, Live TV*. To change
it: *Settings → Skin settings → Customise shortcuts → Widgets*. This opens the
menu editor ("Edit categories and widgets"), where you can:

1. **Add** an item **Home** with the rows below (see *The Home tab*). The
   editor gives every item an action; set them all to `Action(Right)` over
   SSH afterwards ([below](#ok-moves-into-the-rows)), so OK moves into the
   rows instead of opening another screen.
2. **Add** an item **Games** (action: *Games*), with a widget from *Games*.
3. **Move** items into the order above, and **delete** *Discover* (the
   Search hub, which the built-in search replaces), *TV Shows* and *Music*.

Leaving the editor rebuilds the home screen. Rows take a few seconds to fill
the first time.

#### OK moves into the rows

Each menu item runs its action when you press OK on it. Here every item's
action is `Action(Right)`: OK does what **Right** does, and moves into the
item's first row. Home has no screen of its own (out of the box it opened
Kodi's Favourites screen, with its *All items* list). The others used to open
the TV guide, the Games screen and the movie library; those now sit in a
last row called **Browse**, one wide tile each, drawn by the
[Browse Tile add-on](../../scripts/kodi-addons/README.md#browse-tile) in the
theme's navy and rust:

| Item | Browse tile | Opens |
|---|---|---|
| Live TV | **TV guide** · what's on now and next on 1,815 channels | The TV guide |
| Games | **All games** · every game in your sources, then **itch.io** · the whole itch.io shelf | Kodi's Games screen; the itch.io add-on's Browse screen (added by [`scripts/itch-games/games-menu.py`](../../scripts/itch-games/games-menu.py)) |
| Movies | **All movies** · 428 movies, A to Z | The movie library, by title |
| Music | **All stations** · 40 radio stations, by genre | Kodi's Radio screen (Music is added by [`scripts/radio/`](../../scripts/radio/README.md), not by the snippet below) |

The editor only offers windows and add-ons as actions, so set them in the
skin's menu file. After installing the Browse Tile add-on
([`scripts/kodi-addons/`](../../scripts/kodi-addons/README.md#install)):

```bash
ssh root@192.168.1.3 'python3 - <<EOF
import json
p = "/storage/.kodi/userdata/addon_data/script.skinvariables/nodes/skin.arctic.fuse.2/skinvariables-shortcut-sidemenu.json"
menu = json.load(open(p))
# Each item's original action -> the screen its Browse tile opens.
screens = {"ActivateWindow(TVGuide)": "tvguide", "ActivateWindow(games)": "games",
           "ActivateWindow(videos,videodb://movies/titles,return)": "movies"}
for item in menu:
    screen = screens.get(item.get("path"))
    if item.get("label") == "Home" or screen:
        item["path"], item["target"] = "Action(Right)", ""
    if screen:
        rows = [w for w in item.get("widgets", []) if "browsetile" not in w.get("path", "")]
        rows.append({"label": "Browse", "path": "plugin://plugin.program.browsetile/?screen=" + screen,
                     "widget_style": "Banner", "target": "videos", "guid": "guid-browse-" + screen})
        item["widgets"] = rows
    print(item["label"], item["path"])
json.dump(menu, open(p, "w"), indent=4)
EOF
kodi-send --action="RunScript(script.skinvariables,action=buildtemplate,force)"'
```

The home screen reloads after about 20 seconds. Restarting Kodi isn't enough:
the skin only rebuilds its menu by itself when the skin changes, not when this
file does, so the `buildtemplate,force` line is what applies it. (Add
`,no_reload` to it while something's playing: it rebuilds without reloading
the screen, and the change shows from the next restart.) The Favourites are
still in the Options panel. Editing an item in the editor again may put its
action back: run the command again. It only recognises the original actions,
so for an item you've changed in the editor, set its `path` by hand.

#### Start-up: the side menu on Home, Options closed

After a restart Kodi opens on Home with the side menu showing and **Home**
highlighted, and the rows beside it. To get there, Back on Home is set to do
nothing: *Skin settings → Home → Back on Home → Do nothing*, or over SSH:

```bash
ssh root@192.168.1.3 'kodi-send --action="Skin.SetBool(Home.DisableMenuOnBack)"'
```

Without it, the **Options** panel (on the right: Settings, Favourites, Quit…)
opens by itself a few seconds after start-up. The YouTube add-on causes this:
when a YouTube row (Subscriptions, YouTube) fails to load, the add-on presses
Back to leave the failed folder. On a home-screen row there's no folder to
leave, and in this skin Back on Home opens Options. The Options panel still
opens from **Options** at the bottom of the side menu, or with the **Info**
button.

### The Home tab

The first menu item gathers everything in one place, like Google TV's
"For you" page:

| Row | Widget source | Style | What it shows |
|---|---|---|---|
| **Summary** | *Add-ons → Summary* | Banner | One wide tile: the current weather, and a paragraph about this week's culture, art, music, LGBTQ+, tech and gaming events within 10 miles. **OK** shows the whole week as text, day by day (see below) |
| **Continue watching** | *Add-ons → Continue Watching* | Landscape | Channels you watched and videos you didn't finish, newest first (see below) |
| **Christmas**, **Halloween**… (only in season) | Added and removed by [`scripts/seasonal/`](../../scripts/seasonal/README.md) | Landscape | Christmas movies in December, Halloween movies in October, Christian films at Easter, Chinese films and CCTV's Spring Festival Gala at Chinese New Year, the Panamá channels in early November (Fiestas Patrias); no row the rest of the year (see below) |
| **Entertainment** | *TV → Channels → group* `★ Entertainment` | Landscape | Your favourite IPTV channels ([03 · D3](03-media-sources.md#d3-organise-the-channels)): ION, Paramount Network, The Walking Dead Universe, Law & Order, Comedy Central |
| **Cartoons** | *TV → Channels → group* `Cartoons` | Landscape | Live cartoon marathons from YouTube ([03 · D5](03-media-sources.md#d5-live-channels-from-youtube-panamá-cartoon-channels)) |
| **Sports** | *TV → Channels → group* `★ Sports` | Landscape | Your favourite IPTV channels |
| **Panamá** | *TV → Channels → group* `Panamá` | Landscape | Panamanian stations' YouTube live streams ([03 · D5](03-media-sources.md#d5-live-channels-from-youtube-panamá-cartoon-channels)) |
| **Home & Food** | *TV → Channels → group* `★ Home & Food` | Landscape | Free 24/7 channels: Property Brothers, Food Network's Home Cooking and Bobby Flay |
| **Nature & Learning** | *TV → Channels → group* `★ Nature & Learning` | Landscape | PBS (KQED's live broadcast) and PBS Nature |
| **Reality** | *TV → Channels → group* `★ Reality` | Landscape | Pluto TV's 24/7 show channels: Hell's Kitchen, Love Island, Ink Master, Survivor, Big Brother, The Amazing Race, The Challenge, Bar Rescue |
| **LGBTQ+** | *TV → Channels → group* `★ LGBTQ+` | Landscape | Logo (RuPaul's Drag Race), Pride, Revry (Queer as Folk), Real Housewives Vault, Project Runway, America's Next Top Model |
| **YouTube** | *Add-ons → YouTube → Recommendations* | Landscape | Your YouTube home (needs sign-in, [03 · C5](03-media-sources.md#c5-youtube-with-sign-in-official-add-on)) |
| **Subscriptions** | *Add-ons → YouTube → My Subscriptions* | Landscape | New videos from channels you follow (needs sign-in) |

- **A clock** in the bottom-right corner: *Skin settings → Interface →
  **Clock*** (it replaces the studio logo there). Over SSH:
  `kodi-send --action="Skin.SetBool(Furniture.EnableClock)"`. It shows
  Kodi's time zone: if it's an hour or more off, set *Settings → Interface →
  Regional → Timezone country / Timezone* (Arizona: *United States*,
  *America/Phoenix*). LibreELEC starts out on UTC.
- **Channel tiles show what's on:** a channel row shows the current
  programme's artwork from the TV guide, e.g. a cartoon's thumbnail with its
  LIVE badge, and falls back to the channel logo. The bar under a tile is how
  far into that programme it is.
- **Row titles without ★:** the groups keep their ★ in Live TV, where it
  marks them as yours; on Home the row title is just the category. Set it
  with *Rename* on the row in the editor. Change the order with *Move*.
- **Keeping it tidy:** a channel that stops working (unofficial streams come
  and go) is best taken out of `favourites.json`, so it leaves the row and the
  channel number list. See [03 · D3](03-media-sources.md#d3-organise-the-channels).
- **No Search, Recent channels or trending rows:** search is built into the
  skin, Continue watching includes recent channels, and TMDb Helper's
  trending lists can only play titles you own.
- **Library rows** (In progress movies, recently added) live on the *Movies*
  item. Add them to Home too once your library has content.
- **The seasonal row** isn't added in the editor: a daily job puts it after
  Continue watching on a season's first day and takes it away after the
  last (an empty row would show *No Results*). The skin blinks once the
  next time someone's on Home. Titles come from Pluto TV, plus CCTV's Gala from YouTube. See
  [`scripts/seasonal/`](../../scripts/seasonal/README.md).

#### The Summary and Continue watching add-ons

Two small add-ons in this repository make the first two rows. They're not in
any Kodi repository, so install them by copying:

| Add-on | What it does |
|---|---|
| **Summary** (`plugin.program.summary`) | One full-width tile in the theme's navy and rust. Left: the weather Kodi already has (your weather add-on, e.g. Open-Meteo): icon, temperature, conditions, high/low, "feels like", place. Right: a paragraph about the next 7 days within 10 miles of Tempe, picked for people in their 20s and 30s, creatives, without kids (culture, art, music, LGBTQ+, tech, gaming), from Eventbrite, Meetup, Crescent Ballroom, Valley Bar, Marquee Theatre, Downtown Tempe and the library's adult programmes: how many events, the two not to miss, and what else is on. **OK** shows the whole week as text: a header for each day, then each event's time, title, place and kind. Events are fetched every 3 hours, after Home has drawn the tile. |
| **Continue Watching** (`plugin.video.continuewatching`) | Like Google TV's row: TV channels you watched (Kodi's own last-watched times), the YouTube-based Live TV channels (recorded by Grayjay's play-latest patch, since Kodi doesn't record those), and videos you started but didn't finish in Grayjay, newest first. Selecting a channel tunes it; a video resumes. A small background service refreshes the row a few seconds after playback stops. |

```bash
cd scripts/kodi-addons
scp -r plugin.program.summary plugin.video.continuewatching root@192.168.1.3:/storage/.kodi/addons/
ssh root@192.168.1.3 'kodi-send --action=UpdateLocalAddons'
```

Then enable them in *Settings → Add-ons → My add-ons* (Program add-ons →
**Summary**, Video add-ons → **Continue Watching** → **Enable**), and add the
rows in the editor with the styles above. (Only want the weather? The older
**Weather Tile** add-on, `plugin.program.weathertile`, is still there: the
same weather as a Banner tile, OK opens the forecast.) Details:
[`scripts/kodi-addons/`](../../scripts/kodi-addons/README.md).

> **The YouTube rows need a small fix.** The official YouTube add-on (7.4.4)
> crashes when its folders are used as home-screen rows ("'bool' object has
> no attribute 'startswith'" in the log), so *YouTube* and *Subscriptions*
> stay empty. A two-line guard fixes it; see
> [`scripts/kodi-addons/`](../../scripts/kodi-addons/README.md#fix-the-youtube-add-ons-home-rows).
> A YouTube add-on update undoes it: run the command again.

### Look and feel

This setup uses a **navy "aurora" background** with a **rust-red** highlight,
picked to match the living room: the red comes from a photo of the
rust-orange couch, the navy from its cushions.

| What | Setting | Value used here |
|---|---|---|
| Highlight colour (focused item, buttons) | *Skin settings → Customise highlight colours* | Gradient from `#E65C2E` (couch rust) to `#C73524` (brick red) |
| Progress bars | Same screen, *watched progress* colour | `#F27349` |
| Background | *Skin settings → Customise window background → Custom* | A navy night sky with faint stars and blue-teal aurora rays (made with a script, below) |
| Background style | *Skin settings → Background style* | **Fanart (Performance)**: no TMDb Helper blur, so the background shows sharp (see the note below) |
| Artwork behind the rows | *Blur background* (widget settings) | On: the focused item's artwork stays behind the rows |
| Side menu | The expand option on the side menu | Icons **and** labels |
| Font | *Interface → Skin → Fonts* | Default |

Picking colours in the skin's colour screen rebuilds its highlight images
straight away. The skin's **glass** panel options (borders, dark panels) are
left at their defaults.

**Matching your own room:** take a photo of the sofa (or curtains, rug…) in
daylight, and pick a colour from it with any image editor's colour picker.
On a TV, use a brighter, more saturated version than the photo shows
(photos come out darker), and a slightly darker, redder shade of it for the
gradient's second colour.

**The background image:**
[`scripts/skin/make-aurora-background.py`](../../scripts/skin/make-aurora-background.py)
draws it (1920×1080, needs Python with Pillow). It's kept dim so white text
stays readable; `--seed N` gives a different sky. Copy it to the Pi's profile
folder, not the skin's, so a skin update can't remove it:

```bash
python3 scripts/skin/make-aurora-background.py aurora_navy.jpg
ssh root@192.168.1.3 mkdir -p /storage/.kodi/userdata/backgrounds
scp aurora_navy.jpg root@192.168.1.3:/storage/.kodi/userdata/backgrounds/
```

Then pick it under *Skin settings → Customise window background → Custom*
(browse to the `backgrounds` folder in your profile).

> **Custom background shows (almost) black?** With a blurred *Background
> style* (the Quality options), the skin doesn't show your image: it shows a
> small, heavily blurred, mirrored copy made by TMDb Helper. A dark image
> like this one turns near-black. Choose **Fanart (Performance)** instead.
> The blurred copy is also only remade when you pick the background in the
> skin's own settings, not when the setting is changed over SSH.

#### Your own logo instead of Kodi's

The house crest (`files/logo.jpg`, navy and orange on cream) replaces the Kodi
logo in three places. [`scripts/skin/make-logo.py`](../../scripts/skin/make-logo.py)
cuts it out of its cream background and adds an outline, so its navy edge
doesn't disappear into the navy theme (needs Python with Pillow):

```bash
python3 scripts/skin/make-logo.py        # reads files/logo.jpg, writes into files/
```

| File | What it is | Used for |
|---|---|---|
| `logo-white.png`, `logo-black.png` | The crest on transparency, white or black outline, full size | Your own use (white for dark backgrounds, black for light ones) |
| `icon-white.png`, `icon-black.png` | The same, 256×256 | The skin's loading icon and the screensaver |
| `splash.png` | 1920×1080, the crest on navy | Kodi's start-up screen |

Copy them to the Pi:

```bash
ssh root@192.168.1.3 'mkdir -p /storage/.kodi/media
  cd /storage/.kodi/addons/skin.arctic.fuse.2/extras/icons && [ -e kodi.png.orig ] || cp kodi.png kodi.png.orig'
scp files/splash.png root@192.168.1.3:/storage/.kodi/media/splash.png
scp files/icon-white.png root@192.168.1.3:/storage/.kodi/addons/skin.arctic.fuse.2/extras/icons/kodi.png
ssh root@192.168.1.3 'kodi-send --action="ReloadSkin()"'
```

- **Start-up screen:** Kodi shows `special://home/media/splash.png`
  (`/storage/.kodi/media/`) instead of its own while it starts. It's in your
  profile, so updates leave it alone.
- **The skin's icon** (`extras/icons/kodi.png`) is in the middle of its
  loading spinner and on a few dialogs. The skin tints it with the theme's
  text colour: white in this dark theme, so the crest keeps its colours. With a
  light theme, copy `icon-black.png` instead. A skin update puts Kodi's logo
  back: copy it again (`kodi.png.orig` is the original).
- **The screensaver**: see [Step 11](#the-clock-and-weather-layout).

<details>
<summary>Advanced: apply the same look over SSH</summary>

These set the same skin settings the colour screen does, then run the skin's
own colour rebuild (which regenerates the highlight images with Texture
Maker):

```bash
ssh root@192.168.1.3 '
  k() { kodi-send --action="$1" >/dev/null; }
  for p in "" "defaultuser."; do
    k "Skin.SetString(${p}focuscolor.name,ffe65c2e)"
    k "Skin.SetString(${p}gradientcolor.name,ffc73524)"
    k "Skin.SetString(${p}watchedprogresscolor.name,fff27349)"
    k "Skin.SetString(${p}Background.Image,special://profile/backgrounds/aurora_navy.jpg)"
  done
  k "Skin.SetBool(DisableMonochromeHighlight)"     # use the gradient colour
  k "Skin.SetBool(Home.ExpandedMenu)"              # side menu with labels
  k "Skin.SetBool(Furniture.EnableClock)"          # clock, bottom right
  k "Skin.SetBool(Widgets.DontHideArtworkOnClassic)"
  k "Skin.Reset(TMDbHelper.EnableBlur)"            # Background style: Fanart (Performance)
  k "RunScript(script.skinvariables,run_executebuiltin=special://skin/shortcuts/skinvariables-build-colortemplates.json,use_rules,reload=Home)"
  sleep 20; k "ReloadSkin()"'
```

Colours are `AARRGGBB` hex (`ff` = fully opaque). The skin's own blurred
backgrounds are in `special://skin/extras/backgrounds/blur/`: `blue`,
`classic`, `coal`, `green`, `orange`, `pink`, `purple`, `slate`. The rebuilt
highlight images land in
`/storage/.kodi/userdata/addon_data/script.texturemaker/ArcticFuse2-defaultuser/`.
</details>

<details>
<summary>Advanced: set the menu up over SSH instead</summary>

Arctic Fuse 2 keeps your menu in a JSON file. Each item has a `label`,
`icon`, `path` (the Kodi action), `widgets` (its rows), and a unique `guid`:

```
/storage/.kodi/userdata/addon_data/script.skinvariables/nodes/skin.arctic.fuse.2/skinvariables-shortcut-sidemenu.json
```

Back it up, then edit it, e.g. reorder the items, delete items, or add
entries like these:

```json
{
    "label": "Home",
    "icon": "special://skin/extras/icons/house.png",
    "path": "Action(Right)",
    "target": "",
    "widgets": [
        {"label": "Summary", "path": "plugin://plugin.program.summary/",
         "widget_style": "Banner", "target": "videos", "guid": "guid-5a1e0c01"},
        {"label": "Cartoons", "path": "pvr://channels/tv/Cartoons@2/",
         "widget_style": "Landscape", "target": "tvguide", "guid": "guid-5a1e0c03"},
        {"label": "Sports", "path": "pvr://channels/tv/%E2%98%85%20Sports@1/",
         "widget_style": "Landscape", "target": "tvguide", "guid": "guid-5a1e0c04"}
    ],
    "guid": "guid-5a1e0c02"
}
```

A channel group's path is `pvr://channels/tv/<group name, URL-encoded>@<n>/`:
`@1` for groups from the first IPTV Simple configuration (the IPTV list, e.g.
`★ Sports` → `%E2%98%85%20Sports`), `@2` for the second one (the YouTube
channels: `Cartoons`, `Panam%C3%A1`, `YouTube`). The number is the
configuration's client ID; `sqlite3 /storage/.kodi/userdata/Database/TV46.db
"select sName, iClientId from channelgroups;"` lists them.

For Games, use label `$LOCALIZE[15016]`, icon `gamepad.png`, path
`ActivateWindow(games)` and widget path `sources://games/` (target `games`).

The Home item's other rows use these paths:

| Row | `path` | `target` |
|---|---|---|
| Continue watching | `plugin://plugin.video.continuewatching/?reload=$INFO[Window(Home).Property(ContinueWatching.Reload)]` | `videos` |
| YouTube | `plugin://plugin.video.youtube/special/recommendations/` | `videos` |
| Subscriptions | `plugin://plugin.video.youtube/special/my_subscriptions/` | `videos` |

The `?reload=$INFO[…]` part makes Kodi reload the row whenever the Continue
Watching service changes that value (after playback stops); without it the
row would stay as it was when Home first loaded. With Grayjay instead of the
YouTube add-on, the two YouTube rows are
`plugin://plugin.video.grayjay/?action=home&source=<id>` and
`?action=sub_feed`. The source ID is the `id` in Grayjay's installed
`config.json`; for its official Youtube source it's
`35ae969a-a7db-11ed-afa1-0242ac120002`.
Each `guid` must be new and unique (`guid-` plus 8 hex digits). Then make the
skin rebuild its menu, which is what its own editor does when you close it:

```bash
kodi-send --action="RunScript(script.skinvariables,action=buildtemplate,force)"
```

The home screen reloads after about 20 seconds.
</details>

> **View types:** inside any list, press **Left** to open the side menu →
> **Viewtype**. For YouTube a wide list or landscape grid works best. Kodi
> remembers your choice per kind of content.

## Step 11 (optional): An "ambient mode" screensaver with Kaster

Google TV and Chromecast show photos when idle. Kodi's default screensaver
only dims the screen. **Kaster** shows the same kind of landscape and art
photos, with a clock.

1. *Settings → Add-ons → Install from repository → Kodi Add-on repository →
   Look and feel → Screensaver → **Kaster** → Install*.
2. *Settings → Interface → Screensaver*:
   - **Screensaver mode:** *Kaster*
   - **Wait time:** *5 minutes*
   - Leave **Use dim if paused during video playback** on, so pausing a film
     just dims instead of starting the slideshow.
3. Press **Preview** to try it. Any button exits.

Optional, under *Screensaver → Kaster → Settings*:

| Setting | Suggestion |
|---|---|
| Enable HQ images | On for a 4K TV |
| Wait time before changing image | To taste |
| Hide clock / weather / picture info | Off for the Google TV look, on for photos only |
| Screensaver mode → my pictures folder | Show your own photos instead, e.g. from the NAS |

The photos come from the internet. With the CEC settings from
[Step 7](#step-7-remote-controls), any key on the TV remote ends the
screensaver.

### The clock and weather layout

Out of the box, Kaster puts a Kodi logo bottom left, and the clock, weather
icon and temperature in a row bottom right, above the photo's caption. With
Arctic Fuse 2 the clock is also small: Kaster only has font settings for
Estuary and a few other skins, and falls back to the 30 px body font.
[`scripts/kaster/screensaver-kaster.xml`](../../scripts/kaster/screensaver-kaster.xml)
rearranges it:

```
┌────────────────────────────────────────────────────┐
│                                                    │
│                      (photo)                       │
│                                                    │
│ 3:42 PM                                    ┌─────┐ │
│                      Lake Louise, Canada   │crest│ │
│ ☀ 72°F  Sunny · Tempe, AZ     Photo by …   └─────┘ │
└────────────────────────────────────────────────────┘
```

- **Bottom left**, one block: a big clock (Arctic Fuse 2's 90 px bold font),
  and under it the weather icon, temperature, conditions and place.
- **Bottom right**: the photo's caption (it still fades after 15 seconds),
  and the house crest instead of the Kodi logo.
- Kaster's own settings still work: *Hide clock*, *Hide weather*, *Hide
  picture info* and *Hide Kodi logo* hide each part.

Copy it over Kaster's own (keeping a copy of the original), with the crest
from [Your own logo](#your-own-logo-instead-of-kodis):

```bash
K=/storage/.kodi/addons/screensaver.kaster/resources/skins/default
ssh root@192.168.1.3 "cd $K && for f in 1080i/screensaver-kaster.xml media/kaster-kodi-logo.png; do [ -e \$f.orig ] || cp \$f \$f.orig; done"
scp scripts/kaster/screensaver-kaster.xml root@192.168.1.3:$K/1080i/
scp files/icon-white.png root@192.168.1.3:$K/media/kaster-kodi-logo.png
```

Press *Preview* in the screensaver settings to see it. It's made for Kaster
1.3.6 (what Kodi 21 installs) and 1.4.0, which share the same window.

**Turn off auto-update for Kaster.** When Kaster updates, it puts back its own
layout and the Kodi logo (that's how 1.3.6 → 1.4.0 undid this). Turn off
updates for this one add-on: *Settings → Add-ons → My add-ons → Screensaver →
Kaster →* **Auto-update** off. Or, over SSH (Kodi reads it at the next restart):

```bash
ssh root@192.168.1.3 "sqlite3 /storage/.kodi/userdata/Database/Addons33.db \
  \"insert or ignore into update_rules (addonID, updateRule) values ('screensaver.kaster', 1);\""
```

Kodi still shows a Kaster update in *Available updates*, but won't install it
on its own. To take one by hand, update Kaster and then run the two `scp`
lines above again.

> **Alternatives** in the same list: **Aerial** (Apple TV drone footage),
> **Bing: Photos of the Week**, **Unsplash**, and **Picture Slideshow** for a
> local folder.

---

← [01 · Pi-hole](01-pi-zero-pihole.md) · Next: [03 · Media sources →](03-media-sources.md)
