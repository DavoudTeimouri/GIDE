# NVIDIA server driver (pinned, official repo) — shared reference

Canonical install for Job A (host PF driver) and Job B (whole-GPU guest
driver) across all guides. Guides reference this file; they do not
duplicate the install. Customize: `<branch>`, distro package names,
Secure Boot policy, Fabric Manager need, hold policy.

## Official repositories

| Component | Official source |
|---|---|
| Server driver + open modules | NVIDIA datacenter/CUDA repo for your distro (`developer.download.nvidia.com/compute/cuda/repos/<distro>/x86_64/`). Repo registration + GPG key per NVIDIA datacenter-driver docs. Distro vendor packages pinned to `<branch>` acceptable; third-party auto repos not. |
| Container toolkit | `https://nvidia.github.io/libnvidia-container/<distro>/nvidia-container-toolkit.list` + key `https://nvidia.github.io/libnvidia-container/gpgkey` |
| GPU Operator (Helm) | `helm repo add nvidia https://helm.ngn.nvidia.com/nvidia` |
| Fabric Manager / persistenced | Same `<branch>` from the driver repo above |
| vGPU guest driver (KVM guests only) | NVIDIA AI Enterprise portal (licensed download) |

Register the signed repo first (Ubuntu pattern; adapt distro/version
per NVIDIA docs — keys rotate, take current values):

```bash
curl -fsSL https://developer.download.nvidia.com/compute/cuda/repos/<distro>/x86_64/cuda-keyring_1.1-1_all.deb -o <tmp-dir>/cuda-keyring.deb
sudo dpkg -i <tmp-dir>/cuda-keyring.deb
sudo apt update
apt-cache policy nvidia-driver-<branch>-open
```

RHEL family: official `.repo` + NVIDIA GPG key per NVIDIA docs
(`dnf config-manager`), then same pinned packages. Record repo +
branch in your Step-0 plan. **Never** add third-party driver repos
(RPMFusion/PPA auto picks) for server installs.

## Pre-checks

```bash
uname -r
mokutil --sb-state 2>/dev/null || true   # Secure Boot?
lspci -Dnn | grep -i nvidia
lsmod | grep nouveau || echo "nouveau not loaded"
dpkg -l | grep -E "nvidia|fabricmanager" || echo "no nvidia packages yet"
```

Stop GPU workloads before purging or toggling drivers.

## Purge wrong/mixed set (only if present)

```bash
sudo apt purge -y 'nvidia-*' 'libnvidia-*'
```

## Blacklist nouveau

```bash
sudo tee /etc/modprobe.d/blacklist-nouveau.conf >/dev/null <<'EOF'
blacklist nouveau
options nouveau modeset=0
EOF
sudo update-initramfs -u   # Ubuntu/Debian; RHEL: dracut --force
```

## Install — pinned, open meta-package, no auto-install

Use the `-open` meta-package. **Never** mix
`nvidia-driver-<branch>` (proprietary) with
`nvidia-open-kernel-modules-<branch>` — they conflict.

```bash
sudo apt update
sudo apt install -y linux-headers-$(uname -r) build-essential dkms
sudo apt install -y nvidia-driver-<branch>-open
sudo apt install -y nvidia-fabricmanager-<branch>   # fabric GPUs
sudo apt install -y nvidia-persistenced
sudo systemctl enable nvidia-persistenced nvidia-fabricmanager 2>/dev/null || true
apt-mark hold nvidia-driver-<branch>-open nvidia-fabricmanager-<branch>
```

RHEL: `kernel-devel-$(uname -r) gcc make dkms` first, then same-branch
`nvidia-driver-<branch>-open`, `nvidia-fabricmanager-<branch>`,
`nvidia-persistenced`. Enable services.

## Secure Boot

If enabled and module load fails, enroll the MOK key DKMS provides
(`mokutil --import /var/lib/dkms/mok.key` pattern per distro docs,
confirm in MOK manager) or disable Secure Boot by recorded policy.
Never proceed with mixed/half-loaded modules.

## Reboot + start order

Reboot, then fabric before persistence:

```bash
sudo systemctl start nvidia-fabricmanager
sudo systemctl start nvidia-persistenced
systemctl is-active nvidia-fabricmanager nvidia-persistenced
```

## Verify

```bash
nvidia-smi
nvidia-smi -L
nvidia-smi --query-gpu=index,name,driver_version --format=csv
nvidia-smi --query-gpu=index,pci.bus_id,name --format=csv
dkms status | grep nvidia
lspci -Dnn | grep -i nvidia
```

Expected: every GPU listed, version = pinned `<branch>`, open flavor,
CUDA header ≥ planned toolkit. Record index→BDF + branch + flavor
into your Step-0 plan.

## Notes

- **Host driver mandatory if any GPU is MIG-on** (host owns MIG + VFs),
  even with no host CUDA workload.
- **VFIO-bound devices use no host NVIDIA driver.** Once a PF/VF is
  bound to `vfio-pci`, `nvidia-smi` on host no longer sees it — correct.
  Validate with `lspci -k` = `vfio-pci`.
- **Guest driver mandatory per GPU VM**, installed after passthrough
  works (see KVM guide Step 12). Whole-GPU guest: this file's open
  meta-package. MIG VF guest: AI Enterprise vGPU guest driver +
  `nvidia-gridd` (not open DKMS).
- **One host branch governs all vGPU guests.** vGPU guest driver must
  match the host driver branch.
- **No NVIDIA driver in base templates** unless a dedicated
  whole-GPU `gpu-template` (Job B clones only).
