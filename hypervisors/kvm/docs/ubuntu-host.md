# Ubuntu host setup (24.04 LTS target)

## 1. Base packages

`hypervisors/kvm/ansible/site.yml` installs: `qemu-kvm libvirt-daemon-system libvirt-clients
bridge-utils virtinst ovmf cpu-checker linux-tools-* dmidecode pciutils kmod`,
puts the deploy user in `libvirt,kvm`, enables `libvirtd`, starts network
`default` with autostart.

```bash
ansible-playbook -i <host>, hypervisors/kvm/ansible/site.yml        # or run tasks manually
sudo kvm-ok                                          # VT-x/AMD-V check
```

Ubuntu 22.04 note: stock QEMU 6.2 / libvirt 8 are old for H200 + MIG VFs.
Prefer 24.04 (QEMU 8.2, libvirt 10) or Canonical Server Backports on 22.04.

## 2. IOMMU (required for any passthrough)

BIOS: enable VT-d (Intel) / AMD-Vi (AMD) + SR-IOV if present.

```bash
# /etc/default/grub -> GRUB_CMDLINE_LINUX_DEFAULT
intel: quiet splash intel_iommu=on iommu=pt
amd:   quiet splash amd_iommu=on iommu=pt
sudo update-grub && sudo reboot
dmesg | grep -i iommu
ls /sys/kernel/iommu_groups | wc -l                 # >0 required
lspci -D | grep -i nvidia
```

`hypervisors/kvm/ansible/site.yml` sets the parameter for the detected CPU vendor;
`gide.py check` verifies `/proc/cmdline` + IOMMU groups dir.

## 3. VFIO modules

`/etc/modules-load.d/vfio.conf`: `vfio`, `vfio_iommu_type1`, `vfio_pci`.
Blacklisting `nvidia` is **not** done globally: MIG GPUs keep the host
`nvidia` driver loaded (it owns MIG state and VFs). Binding is per-device
at deploy time (`gide.py bind`), never at boot for all GPUs — a boot-time
blacklist would break host-side `nvidia-smi` MIG management.

## 4. NVIDIA host driver

Install one consistent branch (>= 535 for H200; 570+ recommended, enables
MIG-instance P2P). Proprietary DKMS for vGPU hosts:

```bash
sudo ubuntu-drivers autoinstall   # or: sudo apt install nvidia-driver-570
nvidia-smi                        # all 8 GPUs visible, driver loaded
```

Order matters: driver first, `reboot`, then `gide.py mig apply` /
`gide.py bind`. Toggling MIG on Hopper needs no GPU reset; on pre-Hopper it
did — H200 is fine either way, GIDE verifies state after the command.

MIG mode is **not persistent across reboots**: after reboot, re-run
`python3 hypervisors/kvm/gide_kvm.py mig apply --yes` (enable-skip logic makes it idempotent),
then re-bind VFs/PFs (`gide.py bind`) if the guest VMs use them.
VM autostart (`virsh autostart`) starts guests at boot; bind before start —
if a VF is still on the host `nvidia` driver when libvirt starts the VM,
the VM fails to start. Boot order in GIDE terms:
`mig apply -> bind -> (libvirtd autostart starts VMs)`.

## 5. Verify

```bash
python3 hypervisors/kvm/gide_kvm.py check      # IOMMU cmdline, GPU drivers, NAT, domain XML
python3 hypervisors/kvm/gide_kvm.py status     # MIG profiles/free counts, VF drivers, VM list
```
