# GIDE
# GPU Infrastructure Deployment Engine

Ubuntu host prototyping workspace.

Devices: Ubuntu host nodes with NVIDIA H-series GPUs (H200 141GB), KVM/libvirt, VFIO, MIG.

Local state (never commit):
- `config.yaml` — real inventory (copy of `config.example.yaml`, edited on host)

## Layout

- `gide.py` — stdlib CLI (`plan|check|status|mig apply|bind|vm define|vm start|net check`)
- `lib/` — `config.py` (YAML subset fallback), `mig.py`, `vfio.py`, `domain.py`, `network.py`
- `docs/` — `mig-vm.md`, `full-vfio-vm.md`, `nat-mac-hiding.md`, `ubuntu-host.md`
- `ansible/host.yml` — KVM/IOMMU/libvirt host prerequisites
- `examples/` — rendered `vm-mig-small.xml`, `vm-full-gpu.xml` (validate with `pyxmllint`/`virsh define --dry-run` on target)
- `tests/test_gide.py` — `python3 -m unittest discover -s tests -v`

## Notes

- NAT network `default` hides guest MACs from physical LAN (host MASQUERADE). See `docs/nat-mac-hiding.md`.
- MIG-backed VMs use SR-IOV VF + NVIDIA AI Enterprise vGPU guest driver. See `docs/mig-vm.md`.
