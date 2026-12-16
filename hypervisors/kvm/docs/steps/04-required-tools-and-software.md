## 4. Required Tools and Software

Pick the commands for your distro family.

Ubuntu/Debian:

```bash
sudo apt update
sudo apt install -y qemu-kvm libvirt-daemon-system libvirt-clients \
  bridge-utils virtinst ovmf cpu-checker pciutils kmod libxml2-utils \
  linux-tools-common linux-tools-generic dmidecode jq rsync curl
```

RHEL family:

```bash
sudo dnf install -y qemu-kvm libvirt virt-install virt-viewer \
  bridge-utils edk2-ovmf cpu-checker pciutils kmod libxml2 jq rsync curl
sudo systemctl enable --now libvirtd
```

Common:

```bash
sudo usermod -aG libvirt,kvm "$USER"   # re-login afterwards
sudo systemctl enable --now libvirtd.service libvirtd.socket
kvm-ok
virsh version && virsh list --all
```

### 4.1 Choose Correct GPU Drivers — and Where Each One Installs

Driver choice depends on **how the GPU reaches the VM**. Decide from
the Step 0 GPU plan before installing anything. There are four
different driver jobs; do not confuse them:

| # | Driver job | Installs where? | Required when | Type |
|---|---|---|---|---|
| A | Host PF driver (`nvidia`) | **Host only** | Any MIG-on GPU (host owns MIG + VFs), host CUDA/DCGM use | Server driver, open meta-package (`nvidia-driver-<branch>-open`); vGPU host component only for plan-A MIG VMs (see note) |
| B | Whole-GPU guest driver | **Guest only** (per VM) | PF passed whole via VFIO (MIG-off GPUs, or MIG-inside-guest) | Server driver, open meta-package (`nvidia-driver-<branch>-open`) where supported; otherwise server per support matrix |
| C | vGPU guest driver + license client | **Guest only** (per MIG VM) | MIG VF (SR-IOV VF) passed to VM | NVIDIA AI Enterprise vGPU guest driver |
| D | CUDA toolkit / container toolkit | Where CUDA runs (guest, or host if host compute) | GPU workloads/containers | Version ≤ driver CUDA support |

Placement rules (memorize):

- **Host driver is mandatory if any GPU is MIG-on**, even if the host
  runs no CUDA workload. Without it there are no MIG instances/VFs.
- **VFIO-bound devices use no NVIDIA driver on the host.** Once a PF
  (MIG-off) or VF (MIG-on) is bound to `vfio-pci`, `nvidia-smi` on the
  host no longer sees that device. That is correct — validation of
  bound devices is `lspci -k` = `vfio-pci` (Step 11), not `nvidia-smi`.
- **Guest driver is mandatory in every GPU VM.** A passed-through
  GPU/VF without its guest driver shows in `lspci` but `nvidia-smi`
  fails/absent. Install guest driver *after* passthrough works
  (Step 12 order), except the vGPU license client config which can
  be pre-baked into templates (Step 10 note).
- **One host branch governs all vGPU guests.** vGPU guest driver must
  match the host driver branch (branch rule 4 below). Whole-GPU guests (B) may
  run a different supported branch, but keeping one branch everywhere
  simplifies updates — customize only with a recorded reason.
- **Open kernel modules are the server default** for Jobs A/B where
  NVIDIA supports the GPU (current datacenter GPUs). **Open ≠ vGPU
  guest driver:** Job C guests never use open DKMS; they use the AI
  Enterprise vGPU guest driver. Plan-A hosts additionally install
  the matched vGPU host component (4.2 note). Never mix open +
  proprietary kernel modules on one host.

Decision matrix by GPU plan:

| GPU plan | Host installs | VM receives | Guest installs | License |
|---|---|---|---|---|
| A: MIG-on, instances → VMs (preferred slicing) | A: server/open branch (+ vGPU host component) | VF per VM | C: AI Enterprise vGPU + `nvidia-gridd` | AI Enterprise required |
| B: MIG-off, whole PF → VM | A only if another GPU is MIG-on or host compute needed; bound PF needs none | PF | B: server/open | None |
| C: MIG inside one whole-GPU guest (license-free slicing) | as B | PF | B in guest, then MIG created *inside* guest; containers use guest MIG devices | None |

If plan row A has no AI Enterprise license, do not promise MIG VMs:
fall back to plan C (whole PF to one VM, MIG inside guest) or plan B
(one VM per GPU). Record chosen rows for every GPU in Step 0.

How to pick the branch:

1. Confirm GPU(s) supported by the branch in NVIDIA docs for your
   distro/kernel (datacenter driver matrix).
2. Pick **one** current production branch for host (A), server/open
   modules where supported; never mix open + proprietary on one host.
3. Whole-GPU guests (B): same branch by default.
4. vGPU guests (C): guest driver version from the matched vGPU
   release for the host branch; host component is the NVIDIA vGPU
   host driver package for that branch.
5. CUDA (D): toolkit version ≤ driver's CUDA version shown by
   `nvidia-smi` header; container toolkit installed only where
   containers run.

Confirm before install: Step 0 driver rows filled, plan A/B/C per GPU
chosen, licensing for A rows confirmed or plan changed.

### 4.2 Install Host Driver (Job a) — See Shared Reference

**Follow the shared guide:** `docs/shared/nvidia-driver.md`
(official repo registration, pinned server/open install, headers,
Fabric Manager, hold, Secure Boot, verify).

**KVM-specific notes:**

- **vGPU host exception (plan A only):** MIG VF guests (Job C) also
  need the NVIDIA vGPU **host** driver component from the matched
  vGPU release for `<branch>`, installed per NVIDIA vGPU host docs.
  Do not substitute the plain server package. Record in Step 0.
  Plans B/C hosts use the plain server/open set.
- **Template VMs** (Step 10) must have *no* NVIDIA guest driver baked
  unless a dedicated `gpu-template` (Job B clones only, never Job C).
- After install, record index→BDF + branch + module flavor into
  Step 0.
Optional tools (install only if used in Step 7):

```bash
sudo apt install -y virt-manager tilix tmux htop iotop tcpdump sshpass  # GUI/ops helpers, Ubuntu example
# Cockpit for browser admin: sudo apt install -y cockpit cockpit-machines
```
