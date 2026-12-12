# Pi system settings

Two fixes added after the Pi froze on 2026-12-11 (Wi-Fi lost at 18:19, Kodi's log
stopped at 18:47, no crash log, and the reboot wiped the system log).

| File | On the Pi | What it does |
|---|---|---|
| `journald-00_settings.conf` | `/storage/.cache/journald.conf.d/00_settings.conf` | Keeps the system journal across reboots (30 MB cap) |
| `wifi-powersave-off.service` | `/storage/.config/system.d/` (enabled) | Turns off Wi-Fi power saving at boot |

Deploy:

```sh
PI=root@192.168.0.126
scp journald-00_settings.conf $PI:/storage/.cache/journald.conf.d/00_settings.conf
scp wifi-powersave-off.service $PI:/storage/.config/system.d/
ssh $PI 'systemctl daemon-reload && systemctl enable --now wifi-powersave-off.service'
```

The journal starts persisting at the next boot (or right away with
`systemctl start var-log.mount && journalctl --flush`). After a freeze, read the
previous boot with `journalctl -b -1`.
