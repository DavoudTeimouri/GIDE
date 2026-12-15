# GPU Infrastructure Deployment Engine

Ubuntu host + KVM/libvirt VMs + NVIDIA H200. Per-physical-GPU control of MIG
and vGPU vs full VFIO passthrough, and per-VM NAT networking where the guest
MAC address never leaves the host.

```
  physical host (Ubuntu 24.04, 8x H200)
    |- GPU0-3  MIG enabled   -> host nvidia driver stays loaded
    |                         -> each MIG instance = 1 SR-IOV VF
    |                         -> VF bound to vfio-pci, passed to 1 VM  (vGPU)
    |- GPU4-7  MIG disabled  -> GPU unbound from nvidia, bound to vfio-pci
    |                         -> whole GPU passed to 1 VM              (VFIO)
    |
    '- libvirt default NAT network (virbr0, 192.168.122.0/24)
         guest MAC visible only on virbr0
         host egress = MASQUERADE via host NIC, host MAC on wire
```

## Design decisions (read before running)

| # | Decision | Why / constraint |
|---|----------|------------------|
| 1 | MIG mode is **per physical GPU**, not global | `nvidia-smi -i <gpu> -mig 1\|0` is a per-GPU flag. GPUs 0-3 MIG on, 4-7 MIG off in `config.yaml`. |
| 2 | MIG instances go to VMs as **vGPU (SR-IOV VF)**, not as MIG devices | A MIG GI/CI is not a PCI device and cannot be passed through. The only guest-visible form is the VF created for the instance (`/sys/bus/pci/devices/<GPU>/virtfnN`), bound to `vfio-pci`, and the guest needs the NVIDIA **AI Enterprise (vGPU) guest driver**, not the open kernel driver. See `docs/mig-vm.md`. |
| 3 | Full-GPU VMs on MIG-disabled GPUs use plain **VFIO passthrough** | No license needed, standard NVIDIA data-center driver inside guest. |
| 4 | NAT via libvirt `default` network + host `MASQUERADE` | Guest frames travel host bridge -> NAT -> host NIC. Upstream sees host MAC + host IP only. Guest MAC exists solely on `virbr0`. See `docs/nat-mac-hiding.md`. |
| 5 | `managed="no"` on every `hostdev` | libvirt managed mode only swaps `nvidia` <-> `vfio-pci` for one whole GPU. It would fight the running host driver on MIG GPUs. GIDE owns binding. |
| 6 | No reboot needed for Hopper MIG toggle | H100/H200 support on-demand MIG enable/disable (`nvidia-smi mig -i N -mig 1`). Pre-Hopper needed a reset. GIDE still verifies state after the command. |

> **Licensing warning:** MIG-backed vGPU in a guest requires an NVIDIA AI
> Enterprise license (vGPU software). Without it the guest driver runs in
> evaluation/limited mode. Full-GPU VFIO guests do not need a license.
> Partitioning MIG *inside* a full-passthrough guest (no vGPU license) also
> works — see `docs/mig-vm.md` §3.

## Repository layout

```
GIDE/
  gide.py                 stdlib-only CLI (no deps)
  config.yaml             host inventory: GPUs, MIG policy, VMs, NAT network
  config.example.yaml     same shape, safe defaults = parsed example
  lib/
    mig.py                nvidia-smi MIG enable / GI+CI create / destroy / list
    vfio.py               bind/unbind vfio-pci, parse BDFs, IOMMU groups
    domain.py             libvirt domain XML builder (q35, hostdev, virtio NIC)
    network.py            virsh net-info / net-dumpxml, MASQUERADE verify, MAC leak check
  docs/
    mig-vm.md             MIG -> VF -> VM details, guest driver, profiles on H200
    full-vfio-vm.md       whole-GPU passthrough details
    nat-mac-hiding.md     why NAT hides the MAC, what still leaks, hardening
    ubuntu-host.md        Ubuntu host packages, kernel, IOMMU, driver install order
  examples/
    vm-mig-small.xml      rendered example: 1g.18gb vGPU VM
    vm-full-gpu.xml       rendered example: whole H200 VFIO VM
  tests/
    test_gide.py          stdlib unit tests (YAML subset parser, XML builders), no GPU needed
```

## Quick start

```bash
# 1. Edit inventory (GPUs, MIG policy, VMs). NEVER commit real VM list if it holds secrets.
cp config.example.yaml config.yaml
$EDITOR config.yaml

# 2. Dry-run: prints every nvidia-smi / virsh / sysfs action, changes nothing.
python3 gide.py plan

# 3. Preflight: IOMMU, driver version, GPU inventory vs config, network state.
python3 gide.py check

# 4. Apply MIG policy per GPU (skip GPUs already in desired state).
python3 gide.py mig apply

# 5. Health report: MIG instances, VF bindings, VM GPU attachments.
python3 gide.py status

# 6. Define + start VMs.
python3 gide.py vm define --all
python3 gide.py vm start --all
```

All mutating commands take `--dry-run` implicitly via `plan`; pass `--yes`
to confirm. `gide.py` refuses to run mutating steps without root or
membership in `libvirt`/`kvm` groups, and refuses to destroy a MIG instance
still referenced by a defined VM.

## VM networking: NAT + hidden guest MAC

Requirement: VMs use NAT, and the guest MAC must not be exposed to the
physical network.

How it is satisfied by design, with no extra tooling:

1. Each VM NIC attaches to the libvirt `default` NAT network (`virbr0`).
2. Guest sends frames with the **guest MAC as source** only *inside* the
   host: guest -> `virbr0` (tap) -> host kernel routing/NAT.
3. Host `iptables -t nat -POSTROUTING` MASQUERADE rewrites source IP **and**
   source MAC to the host NIC's, then transmits on the physical NIC.
4. Upstream switch / router / firewall therefore sees exactly one MAC
   (the host's) and one IP (the host's) for all VM traffic. Guest MACs,
   guest IPs (`192.168.122.x`) and guest hostnames never leave the host.

Verification built into GIDE:

```bash
python3 gide.py net check
# - virsh net-info default == active, autostart yes
# - host nat POSTROUTING has MASQUERADE for 192.168.122.0/24 on uplink iface
# - ip neigh / bridge fdb on virbr0 shows guest MACs, uplink neigh shows only host MAC
# - tcpdump hint printed for manual proof on the uplink
```

What NAT does **not** hide (documented in `docs/nat-mac-hiding.md`):
inbound connections need port-forward (`virsh net-update add ip_forward`) or
`ssh -L`; protocols embedding MAC/IP in payload (some discovery/LLMNR/mDNS)
can still leak inside payloads; the host itself always sees guest MACs —
hiding is from the *physical network*, not from the host admin.

If a VM needs a fixed guest MAC (licensing, DHCP reservation inside guest):
set it in `config.yaml` `nic.mac` — it stays host-local under NAT, so it is
safe to pin. GIDE generates a locally-administered MAC
(`52:54:00:xx:xx:xx`) when unset.

## GPU allocation model (8x H200 example)

Default `config.example.yaml` splits the host 4 + 4:

| GPUs | MIG | Guest GPU form | Guest driver | License |
|------|-----|----------------|--------------|---------|
| 0 | on, `1g.18gb` x7 per GPU | vGPU (VF per instance) | NVIDIA AI Enterprise vGPU | NVIDIA AI Enterprise |
| 1 | on, `2g.35gb` + `1g.18gb` ... | vGPU | NVIDIA AI Enterprise vGPU | NVIDIA AI Enterprise |
| 2 | on, `3g.71gb` | vGPU | NVIDIA AI Enterprise vGPU | NVIDIA AI Enterprise |
| 3 | on, `7g.141gb` | vGPU (whole GPU via MIG) | NVIDIA AI Enterprise vGPU | NVIDIA AI Enterprise |
| 4-7 | off | whole GPU, VFIO | standard `nvidia` (proprietary DKMS) | none |

H200 141GB MIG profiles: `1g.18gb`, `1g.18gb+me`, `1g.35gb`, `2g.35gb`,
`3g.71gb`, `4g.71gb`, `7g.141gb`. Exact placement combinations are enforced
by the hardware (`nvidia-smi mig -lGI` on the target host is authoritative;
GIDE queries it live and never guesses profile IDs).

Every MIG instance belongs to exactly one VM. Allocation record is kept in
the VM domain metadata (`<metadata><gide:gpu>`) so `gide.py status` can
reconcile host MIG state against defined VMs, and `mig destroy` refuses to
remove an instance a VM still references.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

No GPU, no libvirt, no root needed: tests cover config parsing, domain XML
rendering, BDF/MAC handling, and the plan formatter.

## Requirements

- Ubuntu 24.04 LTS (22.04 works; QEMU/libvirt from Ubuntu repos may be old —
  see `docs/ubuntu-host.md` for the backports note)
- IOMMU enabled in BIOS + kernel (`intel_iommu=on iommu=pt` or
  `amd_iommu=on iommu=pt`), `vfio-pci` available
- NVIDIA driver >= 535 on host for H200 MIG; vGPU host driver + guest driver
  matched versions for MIG-vGPU VMs
- Python 3.11+, stdlib only
