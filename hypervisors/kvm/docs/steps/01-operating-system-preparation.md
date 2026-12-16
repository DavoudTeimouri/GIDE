## 1. Operating System Preparation

Pick a famous, currently supported server distro with a mature KVM
stack. Tested patterns in this guide are written for Debian-family
systems; RHEL-family equivalents are noted where they differ.

| Distro | Version guidance | KVM stack | Notes |
|---|---|---|---|
| Ubuntu Server LTS | 24.04 LTS (22.04 LTS works, older QEMU/libvirt) | `qemu-kvm`, libvirt 10.x | Default in examples below |
| Debian | 12 (bookworm) | `qemu-system-x86`, libvirt | Close to Ubuntu commands |
| RHEL / Rocky / AlmaLinux | 9.x | `qemu-kvm`, libvirt | Use `dnf`, firewalld, SELinux notes differ |

Install from USB/ISO, choose **Server (minimal)** with OpenSSH server.
During install set: hostname, admin user (password or SSH key), disk
layout (see Step 5), static IP or DHCP reservation on the uplink.

First login checks:

```bash
cat /etc/os-release
hostname
ip -br addr
whoami
```

**Customize:** hostname (`hostnamectl set-hostname <name>`), timezone
(`timedatectl`), locale, users (`adduser`, `usermod -aG sudo <user>`),
SSH keys (`~/.ssh/authorized_keys`, mode 600/700), disable password SSH
only after key login works. Change mirror/repository if your network
requires an internal mirror — every later `apt`/`dnf` step follows it.

Update and reboot once before continuing:

```bash
sudo apt update && sudo apt upgrade -y   # Ubuntu/Debian
# RHEL family instead: sudo dnf update -y
sudo reboot
```

Confirm: `kvm-ok` passes after Step 3 packages; system boots clean;
`ip -br addr` shows the uplink with an address.

---
