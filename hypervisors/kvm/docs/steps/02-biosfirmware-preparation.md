## 2. BIOS/Firmware Preparation

Reboot into BIOS/UEFI setup and enable:

- CPU virtualization: Intel VT-x / AMD SVM
- IOMMU: Intel VT-d / AMD-Vi (required for passthrough)
- SR-IOV if the platform exposes it
- Above 4G decoding / Resizable BAR if offered for large GPUs

Save BIOS settings and boot the installed OS.

Confirm in OS:

```bash
lscpu | grep -i virtual
dmesg | grep -i -E "iommu|dmar"
```

**Customize:** if IOMMU is absent here, fix BIOS first — no later step
can compensate.

---
