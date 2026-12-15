#!/usr/bin/env bash
# GIDE KVM entrypoint. Usage: scripts/kvm.sh <plan|check|status|mig|bind|vm|net> [args...]
# All args pass through to hypervisors/kvm/gide_kvm.py. Mutating ops need --yes there.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec python3 "$ROOT/hypervisors/kvm/gide_kvm.py" "$@"
