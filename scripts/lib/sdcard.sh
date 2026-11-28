# Shared helpers for the LibreELEC flashing scripts. Source it, don't run it.
# shellcheck shell=bash

IMAGE_GLOB="LibreELEC-RPi5.aarch64-*.img*"
DOWNLOAD_URL="https://libreelec.tv/downloads"
# Mount points that mean "this is the computer's own disk, never touch it".
SYSTEM_MOUNTS_RE='^(/|/boot|/boot/efi|/efi|/home|/var|/usr|/var/.*|\[SWAP\])$'

die()  { printf 'error: %s\n' "$*" >&2; exit 1; }
info() { printf '==> %s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }

# Print the image to use: the argument if given, otherwise the newest
# LibreELEC RPi5 image in ~/Downloads.
find_image() {
  local img=${1:-}
  if [[ -z $img ]]; then
    img=$(ls -t "$HOME"/Downloads/$IMAGE_GLOB 2>/dev/null | grep -v '\.sha256$' | head -n1 || true)
    [[ -n $img ]] || die "no LibreELEC RPi5 image in ~/Downloads. Get one from $DOWNLOAD_URL or pass its path with -i."
  fi
  [[ -f $img ]] || die "image not found: $img"
  case $img in
    *.img|*.img.gz|*.img.xz) ;;
    *) die "unsupported image type (want .img, .img.gz or .img.xz): $img" ;;
  esac
  printf '%s\n' "$img"
}

# Check the image against a .sha256 file next to it, if there is one.
verify_checksum() {
  local img=$1 sum="$1.sha256"
  if [[ -f $sum ]]; then
    info "Checking SHA-256 against $(basename "$sum")"
    (cd "$(dirname "$img")" && sha256sum -c --quiet "$(basename "$sum")") \
      || die "checksum mismatch: the download is corrupt, download it again"
  else
    warn "no $(basename "$sum") next to the image, skipping checksum check"
    warn "(it's on $DOWNLOAD_URL next to the image link)"
  fi
}

# Print the decompress command for an image on stdout, as a word list.
decompressor() {
  case $1 in
    *.gz) echo "gzip -dc" ;;
    *.xz) echo "xz -dc" ;;
    *)    echo "cat" ;;
  esac
}

# True if any partition of the disk is mounted somewhere that belongs to the OS.
is_system_disk() {
  lsblk -nro MOUNTPOINTS "$1" 2>/dev/null | grep -Eq "$SYSTEM_MOUNTS_RE"
}

# Print the target SD card: the argument if given, otherwise the only
# removable / SD / USB disk that isn't the system disk.
find_device() {
  local dev=${1:-} name type tran rm
  if [[ -n $dev ]]; then
    [[ $dev == /dev/* ]] || dev="/dev/$dev"
    [[ -b $dev ]] || die "not a block device: $dev"
    [[ $(lsblk -dnro TYPE "$dev") == disk ]] \
      || die "$dev is a partition, give the whole card (e.g. /dev/mmcblk0, /dev/sdb)"
  else
    local candidates=()
    while read -r name type tran rm; do
      [[ $type == disk ]] || continue
      [[ $tran == mmc || $tran == usb || $rm == 1 ]] || continue
      is_system_disk "$name" && continue
      candidates+=("$name")
    done < <(lsblk -dnpro NAME,TYPE,TRAN,RM)
    case ${#candidates[@]} in
      0) die "no SD card found. Insert it, or pass the device with -d" ;;
      1) dev=${candidates[0]} ;;
      *) lsblk -dpo NAME,SIZE,TRAN,MODEL "${candidates[@]}" >&2
         die "several possible cards, pick one with -d" ;;
    esac
  fi
  is_system_disk "$dev" && die "$dev holds this computer's system files, refusing to touch it"
  printf '%s\n' "$dev"
}

# Show what is about to be erased and make the user type the device name.
confirm_wipe() {
  local dev=$1 img=$2 assume_yes=$3 answer
  echo
  echo "Image : $img"
  echo "Target: $dev  (EVERYTHING ON IT WILL BE ERASED)"
  lsblk -po NAME,SIZE,TYPE,TRAN,MODEL,FSTYPE,LABEL,MOUNTPOINTS "$dev"
  echo
  [[ $assume_yes == 1 ]] && return 0
  [[ -t 0 ]] || die "no terminal to ask for confirmation: run this in a terminal window, or pass -y. Nothing was written"
  read -rp "Type '$(basename "$dev")' to continue: " answer || die "aborted, nothing was written"
  [[ $answer == "$(basename "$dev")" ]] || die "aborted, nothing was written"
}

# Unmount every mounted partition of the disk.
unmount_all() {
  local part mnt
  while read -r part mnt; do
    [[ -n $mnt ]] || continue
    info "Unmounting $part ($mnt)"
    sudo umount "$part"
  done < <(lsblk -nrpo NAME,MOUNTPOINT "$1" | tail -n +2)
}
