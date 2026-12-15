# GIDE: GPU Infrastructure Deployment Engine

Multi-hypervisor GPU provisioning. Current backend: KVM only.

Devices: Ubuntu host nodes with NVIDIA H-series GPUs (H200 141GB), MIG, VFIO.

Local state (never commit):
- `config.yaml` — real inventory (copy of `hypervisors/kvm/config.example.yaml`, edited on host)

## Layout

- `gide_core/` — shared Python: `config.py`, `mig.py`, `vfio.py` (no hypervisor logic)
- `hypervisors/kvm/` — `gide_kvm.py`, `domain.py`, `network.py`, `config.example.yaml`,
  `ansible/site.yml` (+ `tasks/{kvm,iommu,nat-network}.yml`), `docs/`, `examples/`
- `scripts/kvm.sh` — bash entrypoint -> `hypervisors/kvm/gide_kvm.py`
- `gide.py` — compat shim -> KVM backend
- `tests/test_gide_kvm.py` — `python3 -m unittest discover -s tests -v`

## Rules

- Ansible = host prep only. Python = deploy logic. Bash = thin entrypoints.
- New hypervisor: `hypervisors/<name>/` + `scripts/<name>.sh`, reuse `gide_core/` where agnostic.
- KVM NAT hides guest MACs from physical LAN. See `hypervisors/kvm/docs/nat-mac-hiding.md`.
- MIG VMs use SR-IOV VF + NVIDIA AI Enterprise vGPU guest driver. See `hypervisors/kvm/docs/mig-vm.md`.
