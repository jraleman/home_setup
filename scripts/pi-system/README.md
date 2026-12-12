# Pi system settings

Fixes added after the Pi froze twice on 2026-12-11. Both times the built-in Wi-Fi went
silent mid-stream (Kodi stuck on "Cache %", the Pi unreachable), and the whole Pi froze a few
minutes later. The laptop stayed online, signal and power were fine, and connman never noticed
the drop. That evening the Pi also got an ethernet cable to the router (192.168.0.125);
Wi-Fi stays connected as 192.168.0.126, which the web remote and docs use.

| File | On the Pi | What it does |
|---|---|---|
| `journald-00_settings.conf` | `/storage/.cache/journald.conf.d/00_settings.conf` | Keeps the system journal across reboots (30 MB cap) |
| `wifi-powersave-off.service` | `/storage/.config/system.d/` (enabled) | Turns off Wi-Fi power saving at boot |
| `network-watchdog.sh` | `/storage/pi-system/` | Pings the router over eth0 and wlan0 every 20 s; after 3 misses logs the link state and reconnects it through connman (at most every 5 min); disconnects an eth0 stuck on a 169.254 address |
| `network-watchdog.service` | `/storage/.config/system.d/` (enabled) | Runs the script |
| `hardware-watchdog.service` | `/storage/.config/system.d/` (enabled) | Arms the BCM2835 hardware watchdog (15 s): a frozen Pi reboots by itself. Kodi's CEC settings wake the TV on start, so the TV turns on after such a reboot |

Deploy:

```sh
PI=root@192.168.0.126
ssh $PI mkdir -p /storage/pi-system
scp journald-00_settings.conf $PI:/storage/.cache/journald.conf.d/00_settings.conf
scp network-watchdog.sh $PI:/storage/pi-system/
scp wifi-powersave-off.service network-watchdog.service hardware-watchdog.service $PI:/storage/.config/system.d/
ssh $PI 'systemctl daemon-reload && systemctl enable --now wifi-powersave-off.service network-watchdog.service hardware-watchdog.service'
```

The journal starts persisting at the next boot (or right away with
`systemctl start var-log.mount && journalctl --flush`).

After a freeze or a stall:

```sh
journalctl --list-boots                   # -b -1 can fail: the Pi has no RTC, so use the boot ID
journalctl -b <boot id> -u network-watchdog
journalctl -b <boot id> -k | tail -50
```

Test the watchdog without touching connman:
`DRY_RUN=1 INTERVAL=1 MISSES=2 GATEWAY=192.168.0.254 sh /storage/pi-system/network-watchdog.sh`.
Turn the hardware watchdog off with `systemctl disable --now hardware-watchdog.service`.
