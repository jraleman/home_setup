#!/usr/bin/env bash
# Option B: flash LibreELEC with Raspberry Pi Imager. Installs Imager if it's
# missing, then writes the image from the command line when this Imager
# version has a CLI mode, or opens the Imager window when it doesn't.
#
#   scripts/flash-libreelec-imager.sh [-i IMAGE] [-d DEVICE] [-y] [-g] [-n]
#
#   -i IMAGE   .img, .img.gz or .img.xz (default: newest LibreELEC RPi5
#              image in ~/Downloads)
#   -d DEVICE  whole card, e.g. /dev/mmcblk0 or /dev/sdb (default: the only
#              SD/USB card found)
#   -y         don't ask for confirmation
#   -g         always open the Imager window
#   -n         dry run: show what would happen, write nothing
set -euo pipefail
source "$(dirname "$(readlink -f "$0")")/lib/sdcard.sh"

image="" device="" assume_yes=0 gui=0 dry_run=0
while getopts "i:d:ygnh" opt; do
  case $opt in
    i) image=$OPTARG ;;
    d) device=$OPTARG ;;
    y) assume_yes=1 ;;
    g) gui=1 ;;
    n) dry_run=1 ;;
    *) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  esac
done

install_imager() {
  if command -v pacman >/dev/null; then
    sudo pacman -S --needed rpi-imager
  elif command -v apt-get >/dev/null; then
    sudo apt-get update && sudo apt-get install -y rpi-imager
  elif command -v dnf >/dev/null; then
    sudo dnf install -y rpi-imager
  else
    die "install Raspberry Pi Imager from https://www.raspberrypi.com/software/ and run this again"
  fi
}

open_gui() {
  info "Opening Raspberry Pi Imager. In the window choose:"
  echo "  Device : Raspberry Pi 5"
  echo "  OS     : Use custom -> $image"
  echo "           (or Media player OS -> LibreELEC -> RPi5)"
  echo "  Storage: the SD card${device:+ ($device)}"
  echo "  Skip OS customisation, then Write."
  rpi-imager >/dev/null 2>&1 &
  disown
}

if ! command -v rpi-imager >/dev/null; then
  if [[ $dry_run == 1 ]]; then
    info "Dry run: rpi-imager isn't installed, would install it"
  else
    info "Raspberry Pi Imager isn't installed, installing it"
    install_imager
  fi
fi

image=$(find_image "$image")
verify_checksum "$image"

has_cli=0
if command -v rpi-imager >/dev/null && rpi-imager --help 2>&1 | grep -q -- '--cli'; then
  has_cli=1
fi

if [[ $gui == 1 || $has_cli == 0 ]]; then
  if [[ $gui == 0 ]] && command -v rpi-imager >/dev/null; then
    info "This Imager version has no command-line mode, using the window instead"
  fi
  device=$(find_device "$device" 2>/dev/null || true)
  [[ $dry_run == 1 ]] && { info "Dry run: would open the Imager window"; exit 0; }
  open_gui
  exit 0
fi

device=$(find_device "$device")
if [[ $dry_run == 1 ]]; then
  confirm_wipe "$device" "$image" 1
  info "Dry run, would run: sudo rpi-imager --cli '$image' $device"
  exit 0
fi

confirm_wipe "$device" "$image" "$assume_yes"
unmount_all "$device"
info "Writing with Raspberry Pi Imager (it verifies the write itself)"
sudo rpi-imager --cli "$image" "$device"

info "Done. Remove the card, put it in the Pi 5 and connect power."
