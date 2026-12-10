# 06 · Maintenance and troubleshooting

## Backups

| What | How | When |
|---|---|---|
| **Pi-hole config** (lists, allow/deny, local DNS, settings) | Dashboard → *Settings → Teleporter → Export*. Restore with *Import* on a fresh install. | After any change |
| **LibreELEC + Kodi** (settings, add-ons, library DB, controller maps) | *Settings → LibreELEC → System → Backup → Create System and Kodi Backup*. Copy the `.tar` from `/storage/backup/` off the device (Samba share `Backup`). | Monthly, and before every major update |
| **Docker data** | Stop containers, then copy `/storage/docker/` off the device. (It's also inside the LibreELEC backup if that backup includes `/storage`.) | Monthly |
| **Game saves / save states** | Inside the LibreELEC backup. Or sync `/storage/.kodi/userdata/addon_data/game.libretro.*` with Syncthing. | — |
| **Whole SD cards** | Optional: image each card with `dd` or Raspberry Pi Imager's backup tools. | Before risky changes |

![Where backups go: export the Pi-hole settings with Teleporter after any change; copy the LibreELEC System and Kodi backup from /storage/backup/ through the Backup Samba share monthly and before major updates; stop the containers and copy /storage/docker/ monthly. Keep at least one copy off both Pis, on the NAS or a laptop, and optionally image each SD card before risky changes.](images/backups.svg)

A good habit: keep at least one copy **off** both Pis (NAS or laptop).

## Monthly routine (10 minutes)

1. **Pi-hole:** `ssh` in → `sudo apt update && sudo apt full-upgrade -y` →
   `pihole -up` → glance at the dashboard for anything odd.
2. **LibreELEC:** check *Settings → LibreELEC → Updates*, read the release notes,
   and update if it's a point release.
3. **Kodi add-ons:** *Settings → Add-ons → My add-ons*. Updates normally install
   automatically. Check that Jellyfin/streaming add-ons still work.
4. **Docker:** pull new images and recreate containers (see
   [05 · Step 6](05-docker-pi5.md#step-6-day-to-day-commands)), then `docker image prune -f`.
5. **Controllers:** charge them. Check for firmware updates every few months.

## Troubleshooting

### Network / Pi-hole

| Symptom | Likely cause | Fix |
|---|---|---|
| Nothing on the network loads any website | Pi-hole is down | Power-cycle the Pi Zero. If it doesn't recover, set the router's DNS back to automatic (see [01 · Safety net](01-pi-zero-pihole.md#safety-net-if-the-pi-hole-dies)). |
| One app/site broken, everything else fine | A needed domain is blocked | Pi-hole *Query Log* → filter by that device → **Allow** the blocked domain. |
| Ads still showing on some devices | Device uses hard-coded DNS or DNS-over-HTTPS | Turn off "Secure DNS"/"Private DNS" in that browser or phone, or block outbound port 53 except from the Pi-hole on the router (if supported). |
| Dashboard shows queries only from the router's IP | Router forwards DNS for clients instead of handing out the Pi-hole's IP | Set the Pi-hole IP in the router's **DHCP** DNS setting (not its WAN DNS), or use Pi-hole's DHCP server. |

### Kodi / LibreELEC

| Symptom | Likely cause | Fix |
|---|---|---|
| Phone app doesn't find *Living Room TV* | Phone on another network (guest Wi-Fi, mobile data), or announcing is off | Same Wi-Fi as the TV. *Settings → Services → General → Announce services to other systems* on. Or add the TV by hand: `192.168.1.3`, port `8080`. |
| Phone app finds the TV but can't control it, or the web remote is blank | *Allow remote control from applications on other systems* or *via HTTP* is off | Turn both on ([02 · Phones and computers](02-pi5-libreelec.md#phones-and-computers)). On the Pi, `netstat -ltn` should show `0.0.0.0:9090` and `0.0.0.0:8080`. |
| Web remote says "Can't reach the TV" | Phone on another network, the TV is off, or its address changed | Same Wi-Fi as the TV; check the address (*Settings → System information → Network*). Reserve it in the router ([02 · Phones and computers](02-pi5-libreelec.md#phones-and-computers)). |
| Web remote's keyboard doesn't pop up when the TV asks for text, or it's a few seconds behind the TV | Port 9090 is closed: *Allow remote control from applications on other systems* is off | Turn it on ([02 · Phones and computers](02-pi5-libreelec.md#phones-and-computers)). The remote still works without it; type in *Remote → Type on the TV* instead. |
| Web remote looks old after you copied a new version | The browser kept the old files | Reload the page (pull down on a phone). A home-screen icon: close it fully and reopen. |
| Web remote shows Chorus 2, or a row is missing | Web interface reset (e.g. after an update), or a channel group was renamed | *Settings → Services → Control → Web interface* → **Living Room TV remote**. For rows, match the names in `ROWS` at the top of `app.js` to the groups in Kodi. |
| No picture / "no signal" | Wrong HDMI port | Use **HDMI0** (next to USB-C power). Try another cable. |
| No picture after unplugging the power, or Kodi stuck in a low resolution | The micro-HDMI plug came loose (it sits next to the power plug), or the Pi booted while the TV was off, so Kodi only found fallback modes | Reseat the cable in HDMI0, then restart (power-cycle, or `systemctl restart kodi`). To stop it happening, save the TV's display data with `getedid create` ([02 · Step 9](02-pi5-libreelec.md#lock-in-your-tvs-display-data-recommended-for-a-fixed-setup)). Check with `cat /sys/class/drm/card1-HDMI-A-1/status`. |
| Lightning bolt / undervoltage warning, choppy audio, slowdowns | Weak power supply or cable (e.g. a phone or Nintendo Switch charger) | Official 27 W supply. See [Power and USB drives](#power-and-usb-drives). |
| USB hard drive's light keeps flashing, drive never appears, audio stutters | The drive can't get enough power to spin up, and keeps restarting | Unplug it. Use the official 27 W supply, or power the drive from a hub with its **own** power adapter. See [Power and USB drives](#power-and-usb-drives). |
| Stuttering on 4K files | H.264 4K (CPU-decoded) or Wi-Fi bandwidth | Use HEVC for 4K. Use Ethernet. |
| Film judder | Refresh rate not switching | *Settings → Player → Videos → Adjust display refresh rate: On start/stop* and set the whitelist ([02 · Step 5](02-pi5-libreelec.md#step-5-picture-settings)). |
| TV remote doesn't work | CEC off on TV | Enable CEC on the TV, and check *Peripherals → CEC Adapter* in Kodi ([02 · Step 7](02-pi5-libreelec.md#step-7-remote-controls)). |
| Video keeps playing after the TV is turned off | CEC "When the TV is switched off" is *Suspend* (does nothing on the Pi 5), or the TV doesn't send its power state | Set it to *Stop playback*. On the TV, turn on its power-sync option (LG: *Auto Power Sync*). |
| NAS source "couldn't connect" | SMB version / credentials / NAS asleep | Set SMB min version to v2. Re-enter credentials. Check the NAS IP reservation. |
| Movies scraped as the wrong title | File/folder naming | Rename to `Title (Year)/Title (Year).ext`. Use *Refresh* on the item and search manually. |
| Add-on install fails: "Installation failed" / *Couldn't connect to server* in the log | Pi has no working internet route, e.g. Ethernet plugged into a computer instead of the router | Unplug the cable or move it to the router. Check with `ssh root@192.168.1.3 curl -I https://kodi.tv`. |
| "PVR manager is starting up: 0%" forever | IPTV Simple Client has no playlist | Add the M3U URL ([03 · D1](03-media-sources.md#d1-install-and-add-a-playlist)) and restart Kodi. |
| TV guide is empty | No XMLTV guide configured, or its IDs don't match the playlist | Add the provider's guide URL, or for iptv-org use the guide builder ([03 · D2](03-media-sources.md#d2-tv-guide-epg)). Last run: `journalctl -u iptv-guide.service -n 20 -o cat`. |
| No sound, TV shows 🚫 on volume (LG) | TV sound output set to an external device | On the TV: *Settings → Sound → Sound Out → Use TV Speaker*. |
| Grayjay sources fail to load / list nothing | grayjay-kodi fell back to its basic engine (no 64-bit `qjs`, or the engine patch is missing) | Check the log (`/storage/.kodi/temp/kodi.log`) for `JS backend: qjs_subprocess`. If it's missing, redo the install in [03 · C4](03-media-sources.md#c4-grayjay-youtube-and-more-without-api-keys-experimental). |
| Grayjay YouTube suddenly stops working | YouTube changed something | Wait for the source to update itself (it checks in the background), or *Grayjay → Check for updates…*. |
| Grayjay notice "Login for a normal YouTube home" | The add-on can't sign in to YouTube, so its home page is generic | Expected. Use **Subscriptions** instead: subscribe on the TV, or copy them from the Grayjay app with `scripts/grayjay/pair-grayjay.sh` ([03 · C4](03-media-sources.md#bring-your-subscriptions-from-the-grayjay-app)). |
| `pair-grayjay.sh`: "no device paired" | The app can't reach the TV | Phone and TV on the same network (not guest Wi-Fi). Sync turned on in the app. Run the script again for a fresh code. |
| A live YouTube channel (Panamá, the cartoon channels) shows nothing / "Error creating demuxer" in the log | Grayjay can't open that live stream (Disney's marathons, for example) | Install and enable the official YouTube add-on: live streams go through it automatically ([03 · D5](03-media-sources.md#d5-live-channels-from-youtube-panamá-cartoon-channels)). |
| **YouTube** group in Live TV missing or empty | No subscriptions yet, the timer isn't running, or no second IPTV Simple configuration | `journalctl -u youtube-guide.service -n 5 -o cat` should show "N channel(s)". Check the configuration in [03 · D4](03-media-sources.md#d4-your-youtube-channels-in-live-tv) and restart Kodi. |
| YouTube: "Invalid or disabled client" | The official add-on has no API keys | Create and enter your own keys ([03 · C5](03-media-sources.md#c5-youtube-with-sign-in-official-add-on)), or use Grayjay instead. |
| YouTube signs you out about once a week | The Google Cloud consent screen is still in *Testing* | Publish it (*OAuth consent screen → Publish app*), then sign in again. |
| YouTube suddenly lists nothing, "quota exceeded" in the log | Your keys' free daily allowance is used up | Wait until the next day (Pacific time). Fewer home-screen YouTube rows means fewer requests. |
| Custom skin background shows black or barely visible | The *Background style* blurs it (TMDb Helper makes a small blurred copy), or the copy is stale after changing the setting over SSH | *Skin settings → Background style → Fanart (Performance)*, or re-pick the image in *Customise window background* ([02 · Look and feel](02-pi5-libreelec.md#look-and-feel)). |
| Home's *YouTube* / *Subscriptions* rows empty, log shows `'bool' object has no attribute 'startswith'` | YouTube add-on 7.4.4 bug with home-screen rows | Apply the two-line fix in [`scripts/kodi-addons/`](../../scripts/kodi-addons/README.md#fix-the-youtube-add-ons-home-rows) (again after each YouTube add-on update). *Subscriptions* also needs sign-in. |
| *Continue watching* doesn't show a channel or video you just watched | The Continue Watching add-on or its service isn't running, or the row's path lacks `?reload=$INFO[…]` | Check the add-on is enabled (*My add-ons → Video add-ons*), then restart Kodi. Row path: see [`scripts/kodi-addons/`](../../scripts/kodi-addons/README.md#install). |
| Weather banner says "Weather not loaded yet" | No weather add-on set, or not fetched yet | *Settings → Services → Weather* → pick a service (e.g. Open-Meteo) and a location. The banner updates next time Home loads. |
| Arctic Fuse 2 row stays empty | Add-on folder slow or failing | Open the same folder directly. If it's empty there too, the add-on is the problem, not the skin. |

### Power and USB drives

The Pi 5 wants **5.1 V at up to 5 A**, which only its official 27 W supply
(or another USB-C PD supply that offers 5 V / 5 A) provides. On anything
else it does two things:

- **It runs under-voltage.** The supply sags below about 4.8 V under load.
  The Pi slows its CPU down, which shows up as stuttering audio and video,
  and Kodi may show a lightning bolt.
- **It limits all USB ports together to 600 mA.** Keyboards and remotes are
  fine. A 2.5" USB hard drive needs about 1 A to spin up, so the port cuts it
  off mid-start, again and again: its light flashes, it never shows up, and
  every cut-off disturbs the other USB devices and the voltage too. A hub
  without its own power adapter doesn't help; it draws from the same 600 mA.

Chargers made for other devices are the usual cause. A Nintendo Switch
charger, for example, gives 15 V to the Switch but only **1.5 A at 5 V**,
which is what the Pi gets.

**Check it** over SSH:

```bash
vcgencmd get_throttled            # throttled=0x0 is good; anything else = power problems since boot
vcgencmd pmic_read_adc EXT5V_V    # should be about 5.1V, not 4.7–4.8V
dmesg | grep -i -E "undervolt|over-current"   # repeated lines = not enough power
```

In `get_throttled`, `0x50000` means "under-voltage happened" and
"throttling happened" since boot. `0x50005` means it's happening right now.

**Fix it:**

1. Use the **official 27 W supply**. The Pi recognises it and allows 1.6 A on
   USB, enough for one portable hard drive plugged straight into a blue USB 3
   port.
2. For more drives, or drives that need more power (3.5" disks), use a
   **USB hub with its own power adapter**, or drives with their own power
   supply.
3. **Don't** set `usb_max_current_enable=1` in `config.txt` to force the
   higher USB limit on a weaker supply. It only removes the safety cap: the
   drive then pulls more than the supply can give, which risks crashes and
   corrupted files on the SD card and the drive.

### RetroPlayer / controllers

| Symptom | Likely cause | Fix |
|---|---|---|
| Controller pairs but buttons do nothing | Not mapped for that profile | *Settings → System → Input → Configure attached controllers*. Map **Kodi Default** and the system profile. |
| Controller won't pair | Wrong mode / old firmware | Put it in the right mode (D-input for 8BitDo Bluetooth). Update firmware from a PC. Remove the old pairing in LibreELEC Bluetooth settings and pair again. |
| Laggy input | Bluetooth interference | Use wired or the 2.4 GHz dongle. Use Ethernet so Wi-Fi isn't competing with Bluetooth. |
| PS1 games fail to start | Missing/misnamed BIOS | Put the correctly named BIOS in the core's `system` folder ([04 · BIOS](04-retroplay-controllers.md#bios-files-ps1-and-some-others)). |
| N64 game slow | Heavy title / high internal resolution | Lower the resolution in the Mupen64Plus-Next add-on settings. Check the Pi's temperature. |
| Can't exit a game | — | **Home/Guide** button or `Esc` opens the in-game menu → *Stop*. |

### Docker

| Symptom | Likely cause | Fix |
|---|---|---|
| Container data gone after reboot | Volume outside `/storage` | Move volumes under `/storage/docker/…`. |
| Jellyfin can't see media | NAS mount not up | `systemctl status storage-nas-media.mount`. Check `What=`/`Options=`. |
| Jellyfin playback buffers on phones | Transcoding on CPU | Enable direct play in the client. Raise its bitrate limit on the LAN. Use compatible formats. |
| Kodi stutters while containers run | Resource contention | `docker stats`. Stop or remove heavy containers, and schedule scans/updates at night. |

## Useful paths and addresses

| What | Where |
|---|---|
| Pi-hole dashboard | `http://192.168.1.2/admin` |
| Kodi web/remote | `http://192.168.1.3:8080` |
| Jellyfin | `http://192.168.1.3:8096` |
| Kodi userdata (LibreELEC) | `/storage/.kodi/userdata/` |
| LibreELEC backups | `/storage/backup/` |
| Systemd mount units | `/storage/.config/system.d/` |
| Docker app data | `/storage/docker/<app>/` |
| Pi-hole config (v6) | `/etc/pihole/pihole.toml` |

> **On the Pi, `paste` publishes.** LibreELEC's `paste` uploads its input to a
> public pastebin (paste.libreelec.tv) instead of joining lines, so never pipe
> anything into it, not even in an `ssh` one-liner. Join lines with
> `tr '\n' ' '`. More in [02 · Step 3](02-pi5-libreelec.md#step-3-first-run-wizard).

---

← [05 · Docker](05-docker-pi5.md) · Back to [00 · Overview](00-overview.md)
