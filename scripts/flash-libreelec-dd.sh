#!/usr/bin/env bash
# Option A: write a LibreELEC image to an SD card with dd, then read it back
# to check the write.
#
#   scripts/flash-libreelec-dd.sh [-i IMAGE] [-d DEVICE] [-y] [-n]
#
#   -i IMAGE   .img, .img.gz or .img.xz (default: newest LibreELEC RPi5
#              image in ~/Downloads)
#   -d DEVICE  whole card, e.g. /dev/mmcblk0 or /dev/sdb (default: the only
#              SD/USB card found)
#   -y         don't ask for confirmation
#   -n         dry run: show what would happen, write nothing
set -euo pipefail
source "$(dirname "$(readlink -f "$0")")/lib/sdcard.sh"

image="" device="" assume_yes=0 dry_run=0
while getopts "i:d:ynh" opt; do
  case $opt in
    i) image=$OPTARG ;;
    d) device=$OPTARG ;;
    y) assume_yes=1 ;;
    n) dry_run=1 ;;
    *) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  esac
done

image=$(find_image "$image")
device=$(find_device "$device")
verify_checksum "$image"
read -ra unpack <<<"$(decompressor "$image")"

if [[ $dry_run == 1 ]]; then
  confirm_wipe "$device" "$image" 1
  info "Dry run, would run:"
  echo "  ${unpack[*]} '$image' | sudo dd of=$device bs=4M conv=fsync status=progress"
  exit 0
fi

confirm_wipe "$device" "$image" "$assume_yes"
sudo -v  # ask for the password now, not halfway through
unmount_all "$device"

info "Writing $(basename "$image") to $device"
"${unpack[@]}" "$image" | sudo dd of="$device" bs=4M conv=fsync status=progress
sync

info "Verifying the write"
size=$("${unpack[@]}" "$image" | wc -c)
sudo blockdev --flushbufs "$device"   # read from the card, not the page cache
if "${unpack[@]}" "$image" | sudo cmp -n "$size" - "$device"; then
  info "Verified $((size / 1024 / 1024)) MiB"
else
  die "verification failed: the card doesn't match the image. Try again or use another card"
fi

info "Done. Remove the card, put it in the Pi 5 and connect power."
