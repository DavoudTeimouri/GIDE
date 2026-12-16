## 3. Kernel: IOMMU + VFIO

### 3.1 Kernel Parameters (Ubuntu/Debian)

```bash
sudo cp /etc/default/grub /etc/default/grub.bak
sudoedit /etc/default/grub
```

Set in `GRUB_CMDLINE_LINUX_DEFAULT` (keep existing options):

```text
Intel: quiet splash intel_iommu=on iommu=pt
AMD:   quiet splash amd_iommu=on iommu=pt
```

```bash
sudo update-grub
sudo reboot
```

RHEL family: edit `GRUB_CMDLINE_LINUX` in `/etc/default/grub`, run
`grub2-mkconfig -o /boot/grub2/grub.cfg`, reboot.

Verify:

```bash
cat /proc/cmdline
ls /sys/kernel/iommu_groups | wc -l
```

Expected: parameters present, group count > 0.

**Customize:** `iommu=pt` (passthrough, recommended for VFIO), add
`intel_iommu=`/`amd_iommu=` vendor only, add `console=`/other params
as needed. Never drop existing params without recording them.

### 3.2 VFIO Modules

```bash
sudo tee /etc/modules-load.d/vfio.conf >/dev/null <<'EOF'
vfio
vfio_iommu_type1
vfio_pci
EOF
sudo modprobe vfio vfio_iommu_type1 vfio_pci
lsmod | grep vfio
```

Do **not** blacklist the NVIDIA driver globally. MIG GPUs keep the host
driver loaded (it owns MIG + VFs). Binding is per-device later.

**Customize:** add `vfio-pci` IDs (`options vfio-pci ids=10de:xxxx,10de:yyyy`)
only for boot-time whole-GPU binding pattern; default guide binds at
deploy time per device instead.

---
