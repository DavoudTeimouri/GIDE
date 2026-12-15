#!/usr/bin/env bash
# GIDE KVM entrypoint (bash only, no Python).
# Usage:
#   scripts/kvm.sh plan|check|status [--config FILE]
#   scripts/kvm.sh mig <enable|disable|create|destroy> <gpu> [profile...] [--yes]
#   scripts/kvm.sh bind <bdf>... [--yes]
#   scripts/kvm.sh vm define|start <vm-name> [--yes]
#   scripts/kvm.sh net check
# Inventory: hypervisors/kvm/config.example.yaml (copy to config.yaml, never commit).
# VM define renders XML inside repo .gide-tmp/, removes it after virsh define.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KVM="$ROOT/hypervisors/kvm"
CFG="$KVM/config.yaml"
YES=0
for a in "$@"; do [ "$a" = "--config" ] && PKG=1; done
# extract --config <file> if present
args=(); while [ $# -gt 0 ]; do
  case "$1" in --config) CFG=$2; shift 2;; *) args+=("$1"); shift;; esac
done
set -- "${args[@]:-}"
for a in "$@"; do [ "$a" = "--yes" ] && YES=1; done

die() { echo "$@" >&2; exit 2; }
tmp_init() { mkdir -p "$ROOT/.gide-tmp"; }
tmp_rm() { rm -rf "$ROOT/.gide-tmp"; }
trap tmp_rm EXIT

# --- small YAML readers (Ansible inventory shape; fallback: use Ansible) ---
# These read the example-friendly subset only. For production runs prefer
# `ansible-playbook hypervisors/kvm/ansible/deploy.yml -e config=...`.
name_of() { grep -E "^  - name:" "$1" 2>/dev/null | awk '{print $3}' || true; }

cmd=${1:-}; shift || true
case "$cmd" in
  plan)
    echo "# GIDE KVM plan (dry-run)" ; echo "config: $CFG"
    echo "MIG:  $KVM/scripts/mig.sh  (per-GPU, profile IDs from nvidia-smi -lgip)"
    echo "VFIO: $KVM/scripts/vfio.sh bind <bdf>... --yes"
    echo "VMs:  ansible-playbook hypervisors/kvm/ansible/deploy.yml -e config=$CFG (check mode = plan)"
    echo "NAT:  virsh net-start default; virsh net-autostart default  # guest MAC stays on virbr0"
    grep -n "profile:" "$CFG" 2>/dev/null || echo "(no config.yaml; copy config.example.yaml)" ;;
  check)
    echo "## Host"; grep -q "iommu=on" /proc/cmdline 2>/dev/null && echo "[OK] IOMMU cmdline" || echo "[FAIL] IOMMU cmdline"
    ls /sys/kernel/iommu_groups >/dev/null 2>&1 && echo "[OK] IOMMU groups" || echo "[FAIL] IOMMU groups"
    echo "## NAT"; "$KVM/scripts/net.sh" check || true ;;
  status)
    command -v nvidia-smi >/dev/null && nvidia-smi -L || echo "nvidia-smi unavailable"
    "$KVM/scripts/mig.sh" list "${1:-0}" 2>/dev/null || true
    virsh list --all 2>/dev/null || echo "virsh unavailable" ;;
  mig)    "$KVM/scripts/mig.sh" "$@" ;;
  bind)   "$KVM/scripts/vfio.sh" bind "$@" ;;
  net)    "$KVM/scripts/net.sh" "$@" ;;
  vm)
    sub=${1:-}; name=${2:-}; [ -n "$sub" ] && [ -n "$name" ] || die "usage: kvm.sh vm <define|start> <vm-name> [--yes]"
    case "$sub" in
      define)
        tmp_init
        out="$ROOT/.gide-tmp/$name.xml"
        echo "render via Ansible (Jinja2 template): hypervisors/kvm/ansible/templates/domain.xml.j2 -> $out"
        echo "then: virsh define $out $([ "$YES" = 1 ] || echo '# dry-run, add --yes')" ;;
      start) [ "$YES" = 1 ] && virsh start "$name" || echo "+ virsh start $name" ;;
      *) die "usage: kvm.sh vm <define|start> <vm-name> [--yes]" ;;
    esac ;;
  *) die "usage: kvm.sh <plan|check|status|mig|bind|vm|net> ..." ;;
esac
