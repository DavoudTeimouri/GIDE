## 1. Operating System Preparation

Famous supported server distros:

| Distro | Guidance |
|---|---|
| Ubuntu Server LTS | 24.04 LTS (22.04 LTS works) |
| Debian | 12 (bookworm) |
| RHEL / Rocky / AlmaLinux | 9.x |

Install minimal server + OpenSSH on bare metal. Set hostname, admin
user, static LAN IP or DHCP reservation, timezone, SSH keys
(`~/.ssh/authorized_keys`, 600/700). Update once, reboot:

```bash
cat /etc/os-release && hostname && ip -br addr
sudo apt update && sudo apt upgrade -y   # RHEL: sudo dnf update -y
sudo reboot
```

BIOS: enable virtualization extensions only if you later run VMs on
this host (not part of this guide). Kernel IOMMU parameters are
**not** required for bare-metal K3s GPU containers.

**Customize:** hostname, static IP vs reservation, swap off
(`swapoff -a`, remove from `/etc/fstab`), time sync, internal mirrors.

Confirm: host boots, SSH reachable on LAN IP, unique hostname.

---
