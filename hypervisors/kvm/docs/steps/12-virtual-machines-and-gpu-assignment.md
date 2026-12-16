## 12. Virtual Machines and GPU Assignment

Create/attach GPU per VM. Start from template clones (Step 10) when
available; never attach a GPU to a running base template.

Create from template example (Ubuntu family flags; adjust per Step 10):

```bash
virsh define <vm-name>.xml          # or virt-install … --import --disk <clone>,BACKING…
virsh list --all
```

Attach the GPU with a `<hostdev>` snippet kept **inside this repo**
(e.g. `.gide-tmp/<vm>-gpu.xml`, delete after attach):

MIG VM (source = VF BDF) / whole-GPU VM (source = PF BDF) — same shape:

```xml
<hostdev mode="subsystem" type="pci" managed="no">
  <driver name="vfio"/>
  <source><address domain="0x<domain>" bus="0x<bus>" slot="0x<slot>" function="0x<fn>"/></source>
  <rom bar="off"/>
</hostdev>
```

Split recorded BDF `0000:18:00.1` → domain `0x0000`, bus `0x18`,
slot `0x00`, function `0x1`.

```bash
virsh attach-device <vm> .gide-tmp/<vm>-gpu.xml --persistent
rm -rf .gide-tmp/<vm>-gpu.xml
virsh start <vm>
virsh autostart <vm>
virsh dumpxml <vm> | grep -A6 hostdev
```

Why `managed="no"`: libvirt managed mode swaps the whole PF driver
and fights the host driver owning MIG. You own every binding.

**Customize:** vCPU/RAM (`virsh setvcpus/setmaxmem` or XML edit,
Step 13), disk size (Step 10 clone size), NAT network + guest MAC/IP per VM (Step 9),
guest MAC (stable `52:54:00:…`, host-local under NAT, Step 9),
autostart on/off, UEFI vs BIOS (`<os><type machine="q35">` + OVMF
firmware paths from Step 4 distro), graphics (VNC/SPICE/none).

Guest drivers after first GPU boot — install **inside the guest**
matching its plan row (Step 4.1). Order per VM:

1. Shut VM down, confirm hostdev source + `vfio-pci` binding (above).
2. Start VM **without** expecting CUDA yet; confirm in guest:
   `lspci | grep -i nvidia` shows the device.
3. Install the correct guest driver (below), reboot guest.
4. Verify `nvidia-smi` in guest (below). Fix branch/type mismatch
   before installing CUDA/containers.

**Whole-GPU guest (Jobs B / plan B or C)** — pinned server branch,
no auto-install (same rule as 4.2):

```bash
# Inside guest:
sudo apt purge -y 'nvidia-*' 2>/dev/null || true   # if wrong/mixed set present
sudo apt install -y linux-headers-$(uname -r) build-essential dkms
sudo apt install -y nvidia-driver-<branch>-open
sudo apt install -y nvidia-fabricmanager-<branch>   # only if guest got fabric GPUs
sudo apt-mark hold nvidia-driver-<branch>-open
sudo systemctl start nvidia-fabricmanager 2>/dev/null || true
sudo reboot
nvidia-smi                        # expect full supported GPU
```

Remove any conflicting/mixed driver packages in this guest first
(`dpkg -l | grep nvidia`); keep exactly the pinned server set.
RHEL guests: dnf equivalents with same branch.
Plan C only: after Job B verifies, run MIG commands *inside* this
guest (`nvidia-smi -mig 1`, `-cgi … -C`) and attach guest MIG devices
to containers/workloads in the guest. Host stays MIG-off for this GPU.

**MIG VF guest (Job C / plan A)** — AI Enterprise vGPU, license required:

```bash
# Inside guest, from the NVIDIA vGPU guest driver package matching
# the HOST branch (Step 4.1). Do NOT use distro auto-install / open here.
# Generic sequence; exact package names per NVIDIA vGPU docs:
sudo systemctl stop nvidia-gridd 2>/dev/null || true
# install <vgpu-guest-driver-package> for host branch <branch>
sudo systemctl enable --now nvidia-gridd   # license client checkout
sudo reboot
nvidia-smi                        # expect ONLY this MIG profile/device
cat /var/log/nvidia-gridd.log 2>/dev/null || journalctl -u nvidia-gridd --no-pager | tail -20
```

Configure the license server/token per NVIDIA licensing docs
(`gridd.conf` license server) before expecting full entitlement;
without it the guest runs evaluation/limited. Never install Job B
packages into a Job C guest — remove conflicting
`nvidia-driver`/open DKMS first.

**CUDA / containers (Job D)** — only after guest `nvidia-smi` passes:

```bash
nvidia-smi   # read CUDA Version in header first
# install toolkit ≤ that version, or container toolkit in guest/host
# where containers actually run; verify: nvcc --version / docker run … nvidia-smi
```

**Customize:** guest branch (= host branch for C; = host branch
default for B), license server address/token, CUDA major version,
persistenced in guest (`nvidia-persistenced` service).

Verify in guest: whole-GPU shows full GPU; MIG guest shows only its
assigned MIG instance/profile; `lspci` present in both.

Confirm: every VM `dumpxml` hostdev source matches Step 0 table;
one GPU/VF per VM; guest sees intended device.

---
