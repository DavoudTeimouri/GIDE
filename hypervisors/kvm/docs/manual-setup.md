# KVM setup guide

Text-only, step-by-step manual guide. No scripts, no Ansible, no
automation in this phase. Follow the steps in order on the target
host. Confirm each expected result before moving on.

> **How to customize every step:** each step lists the default command
> or value, then a **Customize** note telling you what to change, where
> the value lives, and how to check it. Replace every `<placeholder>`
> with values from your host. Copy a step block, edit the placeholders,
> run it, verify output. Never copy MIG profile IDs, BDFs, MACs, or
> paths from another machine.

Supported GPU = any NVIDIA GPU that supports MIG and PCIe passthrough
on your driver branch. GPU model is never assumed in this guide.

---

## 0. Record your plan first

Fill this table before changing anything. Everything later reads from it.

| Item | Your value |
|---|---|
| Host OS + version | `<e.g. Ubuntu Server 24.04 LTS>` |
| Hostname | `<gpuhost01>` |
| Admin user | `<user>` |
| Uplink NIC (physical network) | `<eno1>` |
| Storage pool path (host) | `<e.g. /var/lib/libvirt/images>` |
| Template (golden image) name | `<tpl-<os>>` |
| NAT subnet | `<192.168.122.0/24>` |
| SSH listen / Remote access | `<ssh on host, virsh over SSH>` |

GPU plan (one row per physical GPU):

| GPU index | Physical BDF | MIG on/off | MIG layout (profiles × count) | VM name | Guest GPU source |
|---|---|---|---|---|---|
| 0 | `<bdf>` | on | `<profile×n, ...>` | `<vm>` | VF BDF (Step 12) |
| 1 | `<bdf>` | on | `<profile×n, ...>` | `<vm>` | VF BDF (Step 12) |
| 2 | `<bdf>` | on | `<profiles>` | `<vm>` | VF BDF |
| 3 | `<bdf>` | on | `<full-profile>` | `<vm>` | VF BDF |
| 4 | `<bdf>` | off | none | `<vm>` | PF BDF |
| 5 | `<bdf>` | off | none | `<vm>` | PF BDF |
| 6 | `<bdf>` | off | none | `<vm>` | PF BDF |
| 7 | `<bdf>` | off | none | `<vm>` | PF BDF |

Rules: MIG on/off is **per physical GPU**. One MIG instance → one VM.
Whole GPU → one VM. At least some GPUs MIG on, some MIG off, when that
split is intended.

**Customize:** rename VMs, resize the table to your GPU count, change
the MIG layout column. Later steps never hardcode these values.

Confirm: every row filled, every VM has exactly one GPU source.

---

## 1. Operating system preparation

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

## 2. BIOS/firmware preparation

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

## 3. Kernel: IOMMU + VFIO

### 3.1 Kernel parameters (Ubuntu/Debian)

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

### 3.2 VFIO modules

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

## 4. Required tools and software

Pick the commands for your distro family.

Ubuntu/Debian:

```bash
sudo apt update
sudo apt install -y qemu-kvm libvirt-daemon-system libvirt-clients \
  bridge-utils virtinst ovmf cpu-checker pciutils kmod libxml2-utils \
  linux-tools-common linux-tools-generic dmidecode jq rsync curl
```

RHEL family:

```bash
sudo dnf install -y qemu-kvm libvirt virt-install virt-viewer \
  bridge-utils edk2-ovmf cpu-checker pciutils kmod libxml2 jq rsync curl
sudo systemctl enable --now libvirtd
```

Common:

```bash
sudo usermod -aG libvirt,kvm "$USER"   # re-login afterwards
sudo systemctl enable --now libvirtd.service libvirtd.socket
kvm-ok
virsh version && virsh list --all
```

NVIDIA host driver (supported branch for your GPU + distro). Ubuntu
example:

```bash
sudo ubuntu-drivers autoinstall
sudo reboot
nvidia-smi
nvidia-smi -L
nvidia-smi --query-gpu=index,pci.bus_id,name --format=csv
lspci -Dnn | grep -i nvidia
```

Record GPU index → BDF mapping into the Step 0 table now.

**Customize:** driver branch (`nvidia-driver-<branch>` package),
Secure Boot module signing, `nouveau` blacklist before driver install
only if using the distro driver package. Verify `nvidia-smi` shows
every GPU before Step 5–6. If a GPU is missing, fix driver/BIOS/power
first.

Confirm: `kvm-ok` OK, `virsh` answers, `nvidia-smi` lists all GPUs.

Optional tools (install only if you will use them in Step 7):

```bash
sudo apt install -y virt-manager tilix tmux htop iotop tcpdump sshpass  # GUI/ops helpers, Ubuntu example
# Cockpit for browser admin: sudo apt install -y cockpit cockpit-machines
```

---

## 5. Storage preparation

Default libvirt directory pool hosts VM disks. Prepare it deliberately.

```bash
lsblk -o NAME,SIZE,TYPE,MOUNTPOINTS
sudo mkdir -p /var/lib/libvirt/images
virsh pool-list --all
virsh pool-info default
```

Create a named pool if you keep images elsewhere (NFS, second disk):

```bash
sudo mkdir -p <pool-path>
sudo virsh pool-define-as --name <pool-name> --type dir --target <pool-path>
sudo virsh pool-autostart <pool-name>
sudo virsh pool-start <pool-name>
virsh pool-refresh <pool-name>
```

Disk image per VM (qcow2, thin):

```bash
qemu-img create -f qcow2 /var/lib/libvirt/images/<vm-name>.qcow2 <size>G
qemu-img info /var/lib/libvirt/images/<vm-name>.qcow2
```

**Customize:** pool type (`dir`, `logical` LVM, `netfs`, `iscsi` —
follow libvirt pool docs for target-server settings), disk size/format
(`raw` only for fixed performance with space reserved), backing files
for templates (Step 11), filesystem (`ext4`/`xfs`), separate data disk
(`--disk path=...,bus=virtio` at install, Step 13).

Best practice: one pool per purpose (`default` for VMs, separate pool
for ISOs/templates), `autostart` on every pool guests depend on, never
place VM disks on the OS root partition if a data volume exists.

Confirm: pool active + autostart, image readable by libvirt
(`virsh pool-refresh` shows it).

---

## 6. Host network preparation

Inventory first:

```bash
ip -br link
ip -br addr
ip route
```

Decide uplink role: host management IP lives on the physical NIC
(or a bond/VLAN). VM NAT uses `virbr0`; bridge mode attaches guests
to a host bridge bound to that uplink. You can run both (Step 9).

Prepare a host bridge only if you plan bridged guests (Step 9B):

Ubuntu netplan example (`/etc/netplan/99-gide.yaml`, customize names):

```yaml
network:
  version: 2
  ethernets:
    eno1:
      dhcp4: false
  bridges:
    br0:
      interfaces: [eno1]
      addresses: [<host-ip>/<prefix>]
      routes:
        - to: default
          via: <gateway>
      nameservers:
        addresses: [<dns>]
```

Apply with `sudo netplan apply`, verify `ip -br addr` shows the IP on
`br0`, not on the bare NIC. RHEL family: immutable connection via
`nmcli connection add type bridge ...` instead of netplan.

**Customize:** NIC name, bond (`bond0` with `mode: 802.3ad` for LACP —
switch must match), VLAN subinterfaces (`br0.100`), MTU (`mtu:` on
bridge/NIC, match switch), static IP vs DHCP reservation.

Confirm: host reachable on uplink/bridge IP; `ip route` default points
via the intended interface.

---

## 7. Management tools (local and remote)

### Local (on host)

```bash
virsh list --all            # domain states
virsh dominfo <vm>          # CPU/RAM/autostart info
virsh dumpxml <vm>          # current XML
virt-top                  # live domains (install: virt-top package)
sudo journalctl -u libvirtd -f   # libvirt logs
```

### Remote over SSH (recommended)

Host side: `ssh` server running, admin key in `authorized_keys`.
User running `virsh` remotely needs `libvirt` group (Step 4) or
polkit auth. Test:

```bash
virsh -c qemu+ssh://<user>@<host>/system list --all
ssh <user>@<host> virsh list --all
```

**Customize:** socket path (`qemu:///system` local rootful default;
consider `qemu:///session` for unprivileged user domains), SSH port,
`~/.ssh/config` host alias, key-only login. For TLS/TCP libvirt
(`libvirtd.conf` `listen_tls`, `auth-tls`) follow libvirt TLS docs —
do not expose unauthenticated TCP libvirt to a network.

### Browser / GUI (optional)

- **Cockpit** (`cockpit-machines`): `https://<host>:9090`, VM create/
  console/snapshots. Customize: firewall rule for 9090, TLS cert.
- **virt-manager** (from your workstation): connects via SSH to
  `qemu+ssh://...` above. Customize: graphics type (SPICE/VNC).

Confirm: remote `virsh list` works without password prompts in your
terminal (key auth) and shows the same domains as local.

---

## 8. Advanced host configurations and best practices

Apply what fits; record deviations in Step 0.

- **CPU pinning / NUMA:** keep guest vCPUs on the NUMA node local to
  its GPU. Check: `lscpu`, `numactl --hardware`,
  `lspci` topology (`-D` / `cat /sys/bus/pci/devices/<bdf>/numa_node`).
  Customize: `<cputune><vcpupin>` in domain XML, `memoryBacking`
  hugepages (`<memoryBacking><hugepages/>`) with host hugepages
  reserved (`vm.nr_hugepages` / grub `hugepages=`).
- **Hugepages:** `cat /proc/meminfo | grep Huge`; customize count to
  guest RAM needs, leave headroom for host.
- **Transparent hugepages / THP:** leave distro default unless latency
  tests justify `madvise`/`never` (`/sys/kernel/mm/transparent_hugepage`).
- **IOMMU isolation:** verify GPU is not grouped with host devices you
  need: `ls /sys/kernel/iommu_groups/<n>/devices/`. Customize BIOS
  ACS override only as last resort (security tradeoff).
- **Power/persistence:** `sudo nvidia-smi -pm 1` (persistence mode),
  review `nvidia-persistenced` service. Customize power cap only with
  thermal headroom confirmed.
- **Fabric-aware placement:** NVLink/NVSwitch GPUs to one VM must stay
  in that one VM; split GPUs across VMs lose fabric between them.
- **Logging/monitoring:** `journald` limits, `logrotate` for libvirt,
  optional node/gpu exporter on host only (it holds GPU handles — stop
  it before VFIO binding, Step 12).
- **Firewall:** host firewall (`ufw` Ubuntu / `firewalld` RHEL):
  allow SSH, Cockpit if used; never expose libvirt TCP/VNC publicly.
  Customize: VNC port range binding to localhost/SSH tunnel.
- **Time sync:** `chrony`/`systemd-timesyncd` active so guest clocks
  and license checks stay sane.
- **Backup note:** VM config = `virsh dumpxml <vm>` + disk image;
  store XML in your docs (outside repo if it contains site values).

Confirm: host tuned values recorded; nothing here breaks `nvidia-smi`
or `virsh list`.

---

## 9. VM network connections: NAT, bridge, and others

Every VM NIC attaches to exactly one libvirt network type. Choose per
VM at install/define time (Step 13). Summary first:

| Mode | libvirt type | Guest MAC on physical LAN? | Use when |
|---|---|---|---|
| NAT (default) | `network` = `default` on `virbr0` | **No** — host MASQUERADE | Guest MAC must stay hidden; outbound only (default choice) |
| Bridged | `bridge` = `br0` (Step 6) | **Yes** | Guest must be a LAN peer with its own IP/MAC |
| Private/isolated | `network` custom, no NAT forward | No (host-local only) | Guest-to-guest/host segment, no internet |
| Hostdev/SR-IOV NIC | `hostdev` network VF | **Yes** | Line-rate NIC passthrough; MAC visible (accept tradeoff) |

Host-level prerequisite for NAT and isolated: libvirt `default`
network (or your custom network) active with autostart.

### 9A. NAT (recommended default; hides guest MAC)

```bash
virsh net-info default
virsh net-start default
virsh net-autostart default
virsh net-dumpxml default
ip link show virbr0
```

Guest NIC (in domain XML / install flags):

```xml
<interface type='network'>
  <source network='default'/>
  <model type='virtio'/>
</interface>
```

How it works: guest frames hit `virbr0` with guest MAC source; host
NAT rewrites source IP **and** MAC to host values; upstream sees only
host IP/MAC. Guest IPs (`192.168.122.x` by default) and guest MACs
never leave the host.

**Customize:** network name/subnet/bridge (define your own network
instead of `default`):

```bash
virsh net-define <my-network.xml>   # bridge name, ip subnet, dhcp range, dns
virsh net-autostart <my-network>
virsh net-start <my-network>
```

Set a stable guest MAC only if the guest/OS or licensing needs it
(any locally administered `52:54:00:xx:xx:xx` works; safe under NAT).
Inbound access options: SSH reverse/local forwarding through host,
`virsh net-update <net> add ip_forward <port> <guest-ip>:<port>`
(add `--config` to persist), or host reverse proxy terminating TLS.

Verify:

```bash
bridge fdb show br virbr0                  # guest MACs here only
sudo iptables -t nat -L POSTROUTING -n | grep MASQUERADE
ip neigh show dev <uplink>                 # host MAC only upstream
sudo tcpdump -i <uplink> -e -nn            # proof with guest traffic running
```

Limits: host admin still sees guest MACs on `virbr0`; payload-embedded
MAC/IP (mDNS/LLMNR/discovery) can leak inside payloads — disable those
services in guest if that matters.

### 9B. Bridged (guest is a LAN peer)

Prerequisite: host bridge from Step 6 (`br0` bound to uplink).

Guest NIC:

```xml
<interface type='bridge'>
  <source bridge='br0'/>
  <model type='virtio'/>
</interface>
```

Guest gets a LAN IP (DHCP or static) and its **real MAC is visible on
the physical network**. Do not use when MAC hiding is required.

**Customize:** bridge name, VLAN tag on guest NIC
(`<vlan><tag id='100'/></vlan>`) when uplink is trunked, guest static
IP/DHCP reservation by MAC on your DHCP server, MTU matching Step 6.

Verify: guest appears in LAN DHCP leases / switch MAC table with its
own MAC; `bridge fdb show br br0` lists the tap.

### 9C. Isolated / private (no NAT, no LAN)

Define a network without `<forward>` (or forward type isolated):

```bash
virsh net-define <isolated.xml>   # <network><name>iso</name><bridge name='virbr1'/>…<ip …/></network>
virsh net-autostart iso
virsh net-start iso
```

Guest NIC: `<interface type='network'><source network='iso'/></interface>`.
Guests reach each other and the host (`virbr1` gateway) only.

**Customize:** subnet, DHCP on/off (static guest IPs), DNS forwarding
off, `virbr1` bridge name (must not collide).

### 9D. Hostdev / SR-IOV NIC VF (passthrough NIC)

Bind the NIC VF to `vfio-pci` (same sysfs pattern as GPU, Step 12),
pass as `<hostdev type='pci'>` network device. Guest driver is the
physical NIC driver. MAC is the VF MAC on the LAN.

**Customize:** VF MAC (`<mac>` in hostdev moves it), link speed/queue
count on VF (`ip link set dev <vf> vf <n> mac ...` host-side).

Confirm for chosen mode: `virsh domiflist <vm>` shows the intended
type/source, traffic flows, and (NAT only) upsteam capture shows
host MAC only.

---

## 10. Template (golden image) preparation

Build one clean VM, install OS + base tools, generalize, clone from it.

1. Create/install a base VM with **no GPU passthrough**, NAT network
   (Step 9A) so updates work. Install OS, security updates, SSH key,
   `cloud-init` if your guests use it, guest agents (`qemu-guest-agent`).
2. Customize the guest: hostname placeholder, remove SSH host keys
   and machine-id if cloning many guests (`rm /etc/ssh/ssh_host_*`,
   `truncate -s 0 /etc/machine-id`, cloud-init `datasource` cleanup),
   clear shell history/logs.
3. Shut down and snapshot/export the base disk:

```bash
virsh shutdown <tpl-vm>
virsh dumpxml <tpl-vm> > <tpl-vm>.xml
qemu-img convert -f qcow2 -O qcow2 /var/lib/libvirt/images/<tpl-vm>.qcow2 \
  /var/lib/libvirt/images/<tpl-name>.qcow2
```

Store the template disk read-only in its pool (chmod/`chattr` per your
policy), keep `<tpl-vm>.xml` with it.

4. Clone per workload with a backing file (fast, thin) or full copy:

```bash
qemu-img create -f qcow2 -b /var/lib/libvirt/images/<tpl-name>.qcow2 \
  -F qcow2 /var/lib/libvirt/images/<vm-name>.qcow2 <size>G
# full copy instead: qemu-img convert -O qcow2 <tpl> <vm-disk>
```

**Customize:** template name/version suffix (`tpl-ubuntu2404-v1`),
disk size on clone (grow only; shrink needs guest shrink first),
cloud-init user-data/meta-data per clone (`--cloud-init` with
virt-install, or `#cloud-config` in guest), hostname/user per clone.

Confirm: two clones boot with distinct host keys/machine-ids, distinct
hostnames, working NAT updates.

---

## 11. GPU preparation: MIG on/off per physical GPU

No workload may own a target GPU during this step (Step 5 check).

### 11A. MIG-off GPUs → whole-GPU VFIO

Repeat per GPU planned MIG off:

```bash
nvidia-smi mig -lgi -i <gpu-index>          # instances? stop VMs using them first
virsh destroy <vm-using-this-gpu>            # if any
sudo nvidia-smi mig -i <gpu-index> -dgi      # destroy instances (no-op if none)
sudo nvidia-smi -i <gpu-index> -mig 0
nvidia-smi -q -i <gpu-index> | grep -A2 "MIG Mode"   # expect Disabled
```

Bind the PF to `vfio-pci` manually:

```bash
BDF=<physical-bdf>
DEV=/sys/bus/pci/devices/$BDF
echo vfio-pci | sudo tee "$DEV/driver_override"
echo 1 | sudo tee "$DEV/remove"
echo 1 | sudo tee "$DEV/rescan"
echo "$BDF" | sudo tee /sys/bus/pci/drivers/vfio-pci/bind
lspci -D -s "$BDF" -k   # expect: Kernel driver in use: vfio-pci
```

Record BDF as the future PF source. **Customize:** nothing here — PF is
the whole card. Rebind to host later with
`echo nvidia > $DEV/driver_override` + remove/rescan (Step 15).

### 11B. MIG-on GPUs → instances + VFs

```bash
sudo nvidia-smi -i <gpu-index> -mig 1
nvidia-smi -q -i <gpu-index> | grep -A2 "MIG Mode"   # expect Enabled
nvidia-smi mig -lgip -i <gpu-index>    # profile IDs (host-authoritative)
nvidia-smi mig -lgipp -i <gpu-index>   # valid placements
```

Create the planned layout (repeat ID per instance; `-C` required):

```bash
sudo nvidia-smi mig -i <gpu-index> -cgi <profile-id>,<profile-id>,... -C
nvidia-smi -L
nvidia-smi mig -lgi -i <gpu-index>
```

A MIG instance is **not** a PCI device. Its guest-visible form is the
SR-IOV VF created by the host driver:

```bash
PF=<physical-bdf>
for f in /sys/bus/pci/devices/$PF/virtfn*; do
  printf '%s -> %s\n' "$f" "$(basename "$(readlink -f "$f")")"
done
```

Record per instance: GPU index | profile | GI/CI | **VF BDF** | VM.
If the VF has `nvidia/current_vgpu_type`, write the vGPU type matching
the profile (per NVIDIA vGPU docs for your driver branch) before binding.

Bind each assigned VF (same pattern as PF above):

```bash
VF_BDF=<vf-bdf>
DEV=/sys/bus/pci/devices/$VF_BDF
echo vfio-pci | sudo tee "$DEV/driver_override"
echo 1 | sudo tee "$DEV/remove"
echo 1 | sudo tee "$DEV/rescan"
echo "$VF_BDF" | sudo tee /sys/bus/pci/drivers/vfio-pci/bind
lspci -D -s "$VF_BDF" -k
```

**Customize:** which GPUs are MIG on/off, profile mix/count per GPU
(only placements `-lgipp` lists), which VF goes to which VM, vGPU type
value. Profile IDs always from this host's `-lgip` output.

Confirm: `nvidia-smi -L` shows planned MIG devices; every instance has
one VF; every VF bound to `vfio-pci`; PF still on host `nvidia` driver.

Destroy layout (return to whole GPU): stop VMs →
`nvidia-smi mig -i <gpu> -dgi` → `nvidia-smi -i <gpu> -mig 0`.

---

## 12. Virtual machines and GPU assignment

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
Step 14), disk size (Step 10 clone size), NIC mode per VM (Step 9),
guest MAC (stable `52:54:00:…` under NAT; any MAC on bridge),
autostart on/off, UEFI vs BIOS (`<os><type machine="q35">` + OVMF
firmware paths from Step 4 distro), graphics (VNC/SPICE/none).

Guest drivers after first GPU boot:

- Whole-GPU guest: standard proprietary NVIDIA data-center driver.
- MIG VF guest: NVIDIA AI Enterprise vGPU guest driver matching host
  branch + license client (`nvidia-gridd`). License required. Open
  kernel module does not drive vGPU VFs.
- License-free slicing alternative: whole PF → one VM, create MIG
  inside that guest for containers (Step 11 commands run in guest).

Verify in guest: `nvidia-smi` shows full GPU or only its MIG profile;
`lspci | grep -i nvidia` present.

Confirm: every VM `dumpxml` hostdev source matches Step 0 table;
one GPU/VF per VM; guest sees intended device.

---

## 13. Changing VMs after creation

All changes: shut guest down first unless noted live-capable.
Edit safely: `virsh dumpxml <vm> > .gide-tmp/<vm>.xml`, edit file
inside repo, validate, `virsh define .gide-tmp/<vm>.xml`, remove temp.

Common changes:

| Change | Manual method |
|---|---|
| vCPU count | `virsh setvcpus --config <vm> <n>` (live: add `--live` if guest supports) |
| RAM | `virsh setmaxmem --config <vm> <MiB>` + `setmem`; hugepages need host reserve (Step 8) |
| Disk grow | `qemu-img resize <disk> <new>G`, then grow guest partition/filesystem (`growpart`/`resize2fs`/`xfs_growfs` in guest) |
| Add disk | `virsh attach-disk <vm> <img> <dev> --persistent` (shut guest for bus change) |
| Change NIC mode/MAC | detach-interface + attach-interface (Step 9 XML forms), or XML edit + define |
| Attach/detach GPU | Step 12 attach; detach: save XML, remove `<hostdev>` block, define, then rebind device per Step 11 |
| Autostart | `virsh autostart <vm>` / `virsh autostart --disable <vm>` |
| Rename | `virsh shutdown`; edit `<name>` + disk path if renaming disk; define new, undefine old |
| Snapshot | `virsh snapshot-create-as <vm> <name> --disk-only --atomic` (external) — customize: internal snapshot, quiesce via guest agent |
| Clone | Step 10 backing-file or full copy, new MAC/hostname/cloud-init |
| Template update | rebuild template (Step 10), re-clone; never update template in place once cloned VMs depend on it |
| Delete VM | `virsh destroy`, `virsh undefine <vm> --remove-all-storage` only if disk deletion intended; otherwise keep disk |

**Customize:** every row — sizes, snapshot naming, backup target
(`virsh vol-*` / external snapshot + `qemu-img convert`), change
window (offline vs live), rollback (keep previous XML/disk copy until
guest boots clean).

Confirm after each change: `virsh dumpxml` diff is only the intended
block, guest boots, `nvidia-smi` in guest unchanged unless GPU changed.

---

## 14. Reboot behavior

MIG layout does not persist across reboot. After host reboot, in order:

1. Verify IOMMU (Step 3), VFIO modules, host driver, GPU inventory.
2. MIG-off GPUs: rebind PF to `vfio-pci` (Step 11A).
3. MIG-on GPUs: enable MIG, recreate instances, rediscover VFs,
   rebind VFs (Step 11B). VF BDFs may change — update Step 0 table.
4. Start NAT/bridge networks; then start VMs (or let autostart run
   only after bindings above).

If a VM autostarted before binding, shut it down, bind, start again.

## 15. Undo / return GPU to host

MIG GPU: `virsh destroy <vm>` →
`nvidia-smi mig -i <gpu> -dgi` → `nvidia-smi -i <gpu> -mig 0`.

Whole-GPU VFIO: `virsh destroy <vm>`, then:

```bash
echo nvidia | sudo tee /sys/bus/pci/devices/<pf-bdf>/driver_override
echo 1 | sudo tee /sys/bus/pci/devices/<pf-bdf>/remove
echo 1 | sudo tee /sys/bus/pci/devices/<pf-bdf>/rescan
sudo systemctl start nvidia-persistenced
nvidia-smi
```

## 16. Confirmation checklist

- [ ] Step 0 table complete, values from this host only.
- [ ] OS supported/current; updates applied; IOMMU groups > 0.
- [ ] `nvidia-smi` lists all GPUs; VFIO modules load.
- [ ] MIG-off: `Disabled` + PF on `vfio-pci`. MIG-on: `Enabled` +
      instances via `-C` + each VF on `vfio-pci`.
- [ ] Networks: NAT active/autostart; bridge/isolated as planned.
- [ ] Template clones distinct keys/hostnames; NAT works pre-GPU.
- [ ] Each VM: one GPU source, `managed="no"`, guest `nvidia-smi` correct.
- [ ] NAT VMs: uplink shows host MAC only; bridge guests show own MAC.
- [ ] Remote `virsh` over SSH works; changes (Step 13) tested once.

## 17. Troubleshooting

| Symptom | Check (step) |
|---|---|
| No IOMMU groups | BIOS + kernel params (2–3) |
| MIG toggle "in use" | Stop owning workload (5, 11) |
| Placement rejected | `-lgip`/`-lgipp` on this GPU (11B) |
| Instance without compute instance | Recreate with `-C` (11B) |
| No VF in `virtfn*` | MIG enabled? instances exist? `nvidia-smi -L` (11B) |
| VM no GPU | `dumpxml` source BDF, binding, `managed="no"` (12) |
| Guest driver fails | VFIO vs vGPU driver type/branch mismatch (12) |
| Guest MAC on LAN unexpectedly | NIC is bridge/hostdev, not NAT `default` (9) |
| Broken after reboot | Repeat Step 14 in order |
| Remote virsh fails | `libvirt` group, SSH key, socket URI (7) |

Automation (Ansible/scripts) comes after this guide is confirmed
end-to-end on the target host. Until then: text commands only.
