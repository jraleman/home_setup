#!/bin/sh
# Network watchdog for the Living Room Pi (busybox sh).
#
# Every INTERVAL seconds it pings the router over each connected interface
# (eth0, wlan0). After MISSES misses in a row it logs what the link looked
# like, then disconnects and reconnects that interface through connman.
# At most one reconnect per interface every COOLDOWN seconds.
#
# Why: on 2026-12-11 the built-in Wi-Fi went silent twice mid-stream
# (Kodi stuck on "Cache %", the Pi unreachable, then a full freeze) while
# connman still thought it was connected.
#
# Also: an eth0 with a 169.254 (no DHCP) address takes the default route and
# cuts the internet, so that link is disconnected.
#
# DRY_RUN=1 logs what it would do without touching connman.

GATEWAY=${GATEWAY:-192.168.0.1}
INTERVAL=${INTERVAL:-20}
MISSES=${MISSES:-3}
COOLDOWN=${COOLDOWN:-300}
DRY_RUN=${DRY_RUN:-0}

log() { echo "$*"; }

# connman service id of the interface's connected service (ready or online)
service_for() {
    mac=$(tr -d : < "/sys/class/net/$1/address" 2>/dev/null)
    connmanctl services | awk -v m="_${mac}_" '$1 ~ /^\*?A?[OR]$/ && index($NF, m) { print $NF; exit }'
}

ipv4_of() { ip addr show dev "$1" 2>/dev/null | awk '$1 == "inet" { sub("/.*", "", $2); print $2; exit }'; }

run_for() {  # run_for <seconds> <command...>: LibreELEC has no timeout(1)
    secs=$1; shift
    "$@" & pid=$!
    ( sleep "$secs"; kill "$pid" 2>/dev/null ) & killer=$!
    wait "$pid"; rc=$?
    kill "$killer" 2>/dev/null
    return $rc
}

connman() {  # connman <disconnect|connect> <service>; a hung Wi-Fi driver can block connmanctl
    if [ "$DRY_RUN" = 1 ]; then log "  (dry run) connmanctl $1 $2"; return; fi
    run_for 60 connmanctl "$1" "$2"
}

evidence() {
    iface=$1
    [ "$iface" = wlan0 ] && iw dev wlan0 link 2>&1 | sed "s/^/  wlan0 link: /"
    ip addr show dev "$iface" 2>&1 | sed "s/^/  $iface: /"
    ip route 2>&1 | sed "s/^/  route: /"
    dmesg 2>&1 | tail -n 15 | sed "s/^/  dmesg: /"
}

reconnect() {
    iface=$1
    svc=$(service_for "$iface")
    log "$iface: router $GATEWAY not answering for $((MISSES * INTERVAL)) s, reconnecting ${svc:-(no connman service)}"
    evidence "$iface"
    [ -n "$svc" ] || return
    connman disconnect "$svc"
    sleep 3
    connman connect "$svc"
    log "$iface: reconnect done, address now $(ipv4_of "$iface")"
}

[ "$DRY_RUN" = 1 ] || sleep 60   # let the links come up after boot
log "watching eth0 and wlan0 (router $GATEWAY, every ${INTERVAL} s, act after $MISSES misses)"

miss_eth0=0; miss_wlan0=0; last_eth0=0; last_wlan0=0
while :; do
    now=$(cut -d. -f1 /proc/uptime)
    for iface in eth0 wlan0; do
        eval "miss=\$miss_$iface; last=\$last_$iface"
        addr=$(ipv4_of "$iface")
        if [ -z "$addr" ]; then
            miss=0                                    # not connected: nothing to watch
        elif [ "${addr#169.254.}" != "$addr" ]; then
            if [ $((now - last)) -ge "$COOLDOWN" ]; then
                svc=$(service_for "$iface")
                log "$iface: link-local address $addr (no DHCP) steals the default route, disconnecting ${svc:-?}"
                [ -n "$svc" ] && connman disconnect "$svc"
                last=$now
            fi
            miss=0
        elif ping -c1 -W2 -I "$iface" "$GATEWAY" >/dev/null 2>&1; then
            [ "$miss" -ge 2 ] && log "$iface: router answering again after $miss missed checks"
            miss=0
        else
            miss=$((miss + 1))
            if [ "$miss" -ge "$MISSES" ] && [ $((now - last)) -ge "$COOLDOWN" ]; then
                reconnect "$iface"
                last=$now
                miss=0
            fi
        fi
        eval "miss_$iface=\$miss; last_$iface=\$last"
    done
    sleep "$INTERVAL"
done
