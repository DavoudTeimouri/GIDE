"""Backward-compat shim: `python3 gide.py ...` -> KVM backend.

Canonical entry: scripts/kvm.sh. New hypervisors: scripts/<name>.sh +
hypervisors/<name>/gide_<name>.py. Remove shim when no caller needs it.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hypervisors.kvm.gide_kvm import main

if __name__ == "__main__":
    main()
