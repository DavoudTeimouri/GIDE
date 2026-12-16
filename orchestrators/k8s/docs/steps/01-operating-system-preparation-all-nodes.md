## 1. Operating System Preparation (All Nodes)

Famous supported server distros:

| Distro | Guidance |
|---|---|
| Ubuntu Server LTS | 24.04 LTS (22.04 LTS works) |
| Debian | 12 (bookworm) |
| RHEL / Rocky / AlmaLinux | 9.x |

Minimal server + OpenSSH per node, bare metal. Unique hostname,
static LAN IP/reservation, SSH keys, time sync. Swap **off**
(required): `swapoff -a`, remove swap from `/etc/fstab`.
Update once, reboot:

```bash
cat /etc/os-release && hostname && ip -br addr
sudo apt update && sudo apt upgrade -y   # RHEL: sudo dnf update -y
sudo reboot
free -h   # swap off
```

BIOS: VT-x/AMD-V on. Kernel IOMMU parameters are **not** required
for bare-metal cluster nodes in this guide.

**Customize:** hostnames, IPs, mirrors (OS + image registries), NTP.

Confirm: nodes reachable by name/IP, swap off, clocks synced.

---
