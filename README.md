# GPU Infrastructure Deployment Engine

GPU host provisioning for Ubuntu + NVIDIA GPUs (H200 today). One engine,
multiple hypervisor backends. Each backend owns its host prep (Ansible),
deploy logic (Python), and shell entrypoints (bash).

```
physical host (Ubuntu 24.04, 8x H200)
  |- GPUs 0-3  MIG enabled   -> each MIG instance = SR-IOV VF -> 1 VM (vGPU)
  |- GPUs 4-7  MIG disabled  -> whole GPU -> vfio-pci -> 1 VM (passthrough)
  '- NAT network (virbr0)    -> guest MAC never leaves host (see KVM docs)
```

## Hypervisors

| Backend | Path | Status | Entry |
|---------|------|--------|-------|
| KVM/libvirt | `hypervisors/kvm/` | implemented | `scripts/kvm.sh`, `python3 hypervisors/kvm/gide_kvm.py` |

Add a hypervisor: copy `hypervisors/kvm/` layout (below), reuse `gide_core/`
when logic is hypervisor-agnostic (MIG, PCI), keep hypervisor specifics
(domain format, NAT) in the backend. No placeholders until implemented.

## Repository layout

```
GIDE/
  gide.py                        # compat shim -> KVM backend (prefer scripts/kvm.sh)
  gide_core/                     # shared, hypervisor-agnostic Python
    config.py                    # YAML load (PyYAML if present, else stdlib subset)
    mig.py                       # nvidia-smi MIG enable / GI+CI create / destroy / list
    vfio.py                      # PCI BDF, vfio-pci binding, SR-IOV VF discovery
  hypervisors/
    kvm/                       # KVM/libvirt backend (current solution)
      gide_kvm.py                # CLI: plan|check|status|mig apply|bind|vm define|vm start|net check
      domain.py                  # libvirt domain XML (q35, hostdev vfio, virtio NAT NIC)
      network.py                 # virsh NAT / MASQUERADE checks, guest MAC derivation
      config.example.yaml        # inventory: GPUs 0-3 MIG-vGPU, 4-7 VFIO-full, 7 VMs
      ansible/
        site.yml                 # playbook -> tasks/{kvm,iommu,nat-network}.yml
      scripts/                   # reserved for KVM-only helpers (empty = none needed)
      examples/                  # vm-mig-small.xml, vm-full-gpu.xml (rendered)
      docs/                      # mig-vm.md, full-vfio-vm.md, nat-mac-hiding.md, ubuntu-host.md
  scripts/
    kvm.sh                       # bash entrypoint -> hypervisors/kvm/gide_kvm.py
  tests/
    test_gide_kvm.py             # unittest, no GPU/libvirt/root needed
  README.md
  AGENTS.md
```

Tooling rule: **Ansible** = host prep only. **Python** (`gide_core/` +
backend) = deploy logic. **Bash** = thin entrypoints only. Nothing else.

## KVM quick start

Full design decisions, H200 MIG profiles, NAT/MAC-hiding details:
`hypervisors/kvm/docs/` + `hypervisors/kvm/config.example.yaml`.

```bash
cp hypervisors/kvm/config.example.yaml config.yaml   # edit BDFs on target host, never commit
./scripts/kvm.sh plan                                # dry-run, changes nothing
ansible-playbook -i <host>, hypervisors/kvm/ansible/site.yml
python3 hypervisors/kvm/gide_kvm.py mig apply --yes  # per-GPU MIG policy
python3 hypervisors/kvm/gide_kvm.py bind --gpu N --yes
python3 hypervisors/kvm/gide_kvm.py vm define --all --yes
python3 hypervisors/kvm/gide_kvm.py check            # IOMMU, drivers, NAT, domain XML
python3 hypervisors/kvm/gide_kvm.py status
python3 hypervisors/kvm/gide_kvm.py net check        # MASQUERADE proof
```

Root `python3 gide.py ...` still works (shim to KVM). Prefer `scripts/kvm.sh`.

Key KVM constraints (unchanged): MIG mode is per-GPU; a MIG instance reaches
a VM only as its SR-IOV VF via `vfio-pci` (`managed="no"`, NVIDIA AI
Enterprise vGPU guest driver); MIG-disabled GPUs use whole-GPU VFIO; NAT via
`default` network hides guest MACs upstream. See `hypervisors/kvm/docs/`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Requirements

Ubuntu 24.04 LTS, IOMMU on, NVIDIA driver >= 535 (570+ recommended),
Python 3.11+ stdlib (PyYAML optional), Ansible + bash on deploy host.
