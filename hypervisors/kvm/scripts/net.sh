#!/usr/bin/env bash
# GIDE KVM: NAT network helpers (bash only).
# Guest MACs stay on virbr0; host MASQUERADE rewrites src IP+MAC upstream.
# Usage:
#   net.sh check [subnet]        # default 192.168.122.0/24
#   net.sh mac <vm-name>         # stable 52:54:00:.. derived from name (sha256)
set -euo pipefail

cmd=${1:-}; shift || true
case "$cmd" in
  mac)
    [ -n "${1:-}" ] || { echo "usage: net.sh mac <vm-name>" >&2; exit 2; }
    h=$(printf %s "$1" | sha256sum | cut -c1-6)
    printf '52:54:00:%02x:%s:%s\n' "$((0x${h:0:2} & 0x3f))" "${h:2:2}" "${h:4:2}" ;;
  check)
    subnet=${1:-192.168.122.0/24}; ok=0
    virsh net-info default 2>/dev/null | grep -q 'Active:.*yes' && echo "[OK] net default active" || { echo "[FAIL] net default active"; ok=1; }
    virsh net-info default 2>/dev/null | grep -q 'Autostart:.*yes' && echo "[OK] net default autostart" || { echo "[FAIL] net default autostart"; ok=1; }
    iptables -t nat -L POSTROUTING -n 2>/dev/null | grep -q MASQUERADE && iptables -t nat -L POSTROUTING -n 2>/dev/null | grep -q "$subnet" \
      && echo "[OK] MASQUERADE for $subnet" || { echo "[FAIL] MASQUERADE for $subnet"; ok=1; }
    ip link show virbr0 >/dev/null 2>&1 && echo "[OK] bridge virbr0 exists" || { echo "[FAIL] bridge virbr0 exists"; ok=1; }
    echo "Proof: bridge fdb show br virbr0 (guest MACs) | ip neigh / tcpdump on uplink (host MAC only)"
    exit "$ok" ;;
  *) echo "usage: net.sh <check [subnet]|mac <vm-name>>" >&2; exit 2 ;;
esac
