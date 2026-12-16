## 17. Troubleshooting

| Symptom | Check (step) |
|---|---|
| No IOMMU groups | BIOS + kernel params (2–3) |
| MIG toggle "in use" | Stop owning workload (5, 11) |
| Placement rejected | `-lgip`/`-lgipp` on this GPU (11B) |
| Instance without compute instance | Recreate with `-C` (11B) |
| No VF in `virtfn*` | MIG enabled? instances exist? `nvidia-smi -L` (11B) |
| VM no GPU | `dumpxml` source BDF, binding, `managed="no"` (12) |
| Guest driver fails | wrong job/flavor (mixed open+proprietary, B↔C, auto pick) or branch mismatch — purge to pinned set, redo 4.1 + Step 12 |
| Fabric Manager failed / NVLink down | same-branch fabricmanager installed, started before persistenced (4.2) |
| Host `nvidia-smi` missing a bound GPU | expected once `vfio-pci` bound; check `lspci -k` (11), not host `nvidia-smi` |
| MIG guest limited/eval mode | license server/token in `nvidia-gridd` config (12) |
| Guest MAC/IP seen on LAN | bridge/hostdev NIC or routed guest subnet — remove, NAT-only (6.5, 9) |
| Guest cannot reach internet | ip_forward (6.3), MASQUERADE/FORWARD (6.4), guest gateway/DNS (9.2) |
| Published port dead | DNAT/proxy + host firewall (9.4); guest binds NAT IP |
| Broken after reboot | Repeat Step 14 in order |
| Remote virsh fails | `libvirt` group, SSH key, socket URI (7) |

Automation (Ansible/scripts) comes after this guide is confirmed
end-to-end on the target host. Until then: text commands only.
