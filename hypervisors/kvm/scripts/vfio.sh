#!/usr/bin/env bash
# GIDE KVM: VFIO binding helpers (bash only).
# Usage:
#   vfio.sh bind <bdf> [bdf...] [--yes]
#   vfio.sh driver <bdf>
# BDF accepted: 0000:18:00.0 | 18:00.0 | 00000000:18:00.0
set -euo pipefail

DRY=0
for a in "$@"; do [ "$a" = "--yes" ] && DRY=1; done

norm() {  # -> 0000:18:00.0
  local b=$1 d rest
  if [ "${#b}" -gt 12 ]; then d=${b%%:*}; rest=${b#*:}; printf '0000:%s\n' "$rest";
  elif [ "$(printf %s "$b" | tr -cd : | wc -c)" -eq 1 ]; then printf '0000:%s\n' "$b";
  else printf '%s\n' "$b"; fi
}

bind_one() {
  local bdf dev=$1
  bdf=$(norm "$bdf"); dev="/sys/bus/pci/devices/$bdf"
  [ -d "$dev" ] || { echo "no such device: $bdf" >&2; return 1; }
  if [ "$DRY" = 1 ]; then
    printf '+ echo vfio-pci > %s/driver_override\n+ echo 1 > %s/remove\n+ echo 1 > %s/rescan\n' "$dev" "$dev" "$dev"
  else
    echo vfio-pci > "$dev/driver_override"
    echo 1 > "$dev/remove"; echo 1 > "$dev/rescan"
    [ -w "/sys/bus/pci/drivers/vfio-pci/bind" ] && echo "$bdf" > /sys/bus/pci/drivers/vfio-pci/bind || true
  fi
  echo "$bdf -> $(driver_of "$bdf")"
}

driver_of() { local d; d=$(norm "$1"); basename "$(readlink -f "/sys/bus/pci/devices/$d/driver" 2>/dev/null || echo none)"; }

cmd=${1:-}; shift || true
case "$cmd" in
  bind) for b in "$@"; do [ "$b" != "--yes" ] && bind_one "$b"; done ;;
  driver) [ -n "${1:-}" ] && driver_of "$1" ;;
  *) echo "usage: vfio.sh <bind <bdf>... [--yes]|driver <bdf>>" >&2; exit 2 ;;
esac
