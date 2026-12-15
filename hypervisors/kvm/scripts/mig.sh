#!/usr/bin/env bash
# GIDE KVM: MIG helpers (bash only). Source or exec.
# Usage:
#   mig.sh enable <gpu-index>
#   mig.sh disable <gpu-index>
#   mig.sh list <gpu-index>
#   mig.sh create <gpu-index> <profile> [profile...]
#   mig.sh destroy <gpu-index>
# Profile IDs resolved live from `nvidia-smi mig -lgip`; never hardcoded.
set -euo pipefail

DRY=0
for a in "$@"; do [ "$a" = "--yes" ] && DRY=1; done

run() {
  if [ "$DRY" = 1 ]; then printf '+ %s\n' "$*"; else "$@"; fi
}

mig_current() { nvidia-smi -q -i "$1" 2>/dev/null | awk '/MIG Mode/{f=1} f&&/Current/{print $3; exit}'; }

profile_id() {  # <gpu> <profile-name> -> id
  nvidia-smi mig -lgip -i "$1" 2>/dev/null | awk -v p="MIG $2" '{for(i=1;i<=NF;i++) if($i=="MIG"){name=$(i+1); id=$(i+2); if(("MIG " name)==p){print id; exit}}}'
}

cmd=${1:-}; shift || true
case "$cmd" in
  enable)
    [ -n "${1:-}" ] || { echo "usage: mig.sh enable <gpu>" >&2; exit 2; }
    [ "$(mig_current "$1")" = "Enabled" ] && { echo "GPU $1: MIG already Enabled"; exit 0; }
    run nvidia-smi -i "$1" -mig 1 ;;
  disable)
    [ -n "${1:-}" ] || { echo "usage: mig.sh disable <gpu>" >&2; exit 2; }
    run nvidia-smi -i "$1" -mig 0 ;;
  list)
    [ -n "${1:-}" ] || { echo "usage: mig.sh list <gpu>" >&2; exit 2; }
    nvidia-smi mig -lgip -i "$1" ;;
  create)
    [ -n "${2:-}" ] || { echo "usage: mig.sh create <gpu> <profile> [profile...]" >&2; exit 2; }
    gpu=$1; shift; ids=""
    for p in "$@"; do
      [ "$p" = "--yes" ] && continue
      id=$(profile_id "$gpu" "$p"); [ -n "$id" ] || { echo "profile $p not found on GPU $gpu" >&2; exit 1; }
      ids="${ids:+$ids,}$id"
    done
    run nvidia-smi mig -i "$gpu" -cgi "$ids" -C ;;
  destroy)
    [ -n "${1:-}" ] || { echo "usage: mig.sh destroy <gpu>" >&2; exit 2; }
    run nvidia-smi mig -i "$1" -dgi ;;
  *) echo "usage: mig.sh <enable|disable|list|create|destroy> ..." >&2; exit 2 ;;
esac
