## 16. Confirmation checklist

- [ ] Step 0 table complete, values from this host only.
- [ ] OS supported/current; updates applied; IOMMU groups > 0.
- [ ] `nvidia-smi` lists all host GPUs; VFIO modules load.
- [ ] Driver jobs A/B/C/D chosen per GPU (4.1); pinned server branch +
      open modules recorded, no auto-install; Fabric Manager state
      recorded; MIG VF licensing confirmed or plan C/B chosen.
- [ ] MIG-off: `Disabled` + PF on `vfio-pci`. MIG-on: `Enabled` +
      instances via `-C` + each VF on `vfio-pci`.
- [ ] Networks: NAT active/autostart; ip_forward=1, MASQUERADE present (6.3–6.4).
- [ ] No VM has bridge/hostdev NIC or LAN IP; guest default via virbr gateway.
- [ ] Template clones distinct keys/hostnames; NAT works pre-GPU.
- [ ] Each VM: one GPU source, `managed="no"`, guest driver type matches
      plan (B whole-GPU / C vGPU+license), guest `nvidia-smi` correct.
- [ ] Uplink shows host MAC/IP only; guest MACs only on virbr; published ports via host DNAT/proxy (9.4).
- [ ] Remote `virsh` over SSH works; changes (Step 13) tested once.
