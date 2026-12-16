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

> **Network rule (non-negotiable):** VMs are never exposed to any
> physical network. Every VM NIC attaches to a host-local NAT network
> (`virbr0` or your custom virbr). All VM traffic — outbound internet,
> inbound published services, guest↔guest, guest↔host management —
> goes through the host. No bridged NICs, no SR-IOV NIC passthrough,
> no VM IP routed on the LAN. See Step 6 (host routing/gateway) and
> Step 9 (NAT-only networks). If a design needs this, stop and redesign
> before Step 9.

---

## 0. Record your plan first

Fill this table before changing anything. Everything later reads from it.

| Item | Your value |
|---|---|
| Host OS + version | `<e.g. Ubuntu Server 24.04 LTS>` |
| Hostname | `<gpuhost01>` |
| Admin user | `<user>` |
| Uplink NIC (physical network) | `<eno1>` |
| Host IP / gateway / DNS (uplink) | `<host-ip>/<prefix>, via <gateway>, dns <dns>` |
| NAT network name / bridge / subnet | `<default / virbr0 / 192.168.122.0/24>` |
| Guest gateway (= host virbr IP) | `<192.168.122.1>` |
| Published services (host port → guest IP:port) | `<none or list, Step 9>` |
| GPU driver branch (host) | `<branch>` |
| GPU driver — whole-GPU guests | `<server/open; branch>` |
| GPU driver — MIG/vGPU guests | `<AI Enterprise vGPU; branch or none>` |
| CUDA / container toolkit (where) | `<host / guest / none>` |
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
split is intended. VM networking is NAT-only through the host
(Step 9); no bridged/passthrough NICs, no guest route off-host (6.5).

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

### 4.1 Choose correct GPU drivers — and where each one installs

Driver choice depends on **how the GPU reaches the VM**. Decide from
the Step 0 GPU plan before installing anything. There are four
different driver jobs; do not confuse them:

| # | Driver job | Installs where? | Required when | Type |
|---|---|---|---|---|
| A | Host PF driver (`nvidia`) | **Host only** | Any MIG-on GPU (host owns MIG + VFs), host CUDA/DCGM use | Server driver, open meta-package (`nvidia-driver-<branch>-open`); vGPU host component only for plan-A MIG VMs (see note) |
| B | Whole-GPU guest driver | **Guest only** (per VM) | PF passed whole via VFIO (MIG-off GPUs, or MIG-inside-guest) | Server driver, open meta-package (`nvidia-driver-<branch>-open`) where supported; otherwise server per support matrix |
| C | vGPU guest driver + license client | **Guest only** (per MIG VM) | MIG VF (SR-IOV VF) passed to VM | NVIDIA AI Enterprise vGPU guest driver |
| D | CUDA toolkit / container toolkit | Where CUDA runs (guest, or host if host compute) | GPU workloads/containers | Version ≤ driver CUDA support |

Placement rules (memorize):

- **Host driver is mandatory if any GPU is MIG-on**, even if the host
  runs no CUDA workload. Without it there are no MIG instances/VFs.
- **VFIO-bound devices use no NVIDIA driver on the host.** Once a PF
  (MIG-off) or VF (MIG-on) is bound to `vfio-pci`, `nvidia-smi` on the
  host no longer sees that device. That is correct — validation of
  bound devices is `lspci -k` = `vfio-pci` (Step 11), not `nvidia-smi`.
- **Guest driver is mandatory in every GPU VM.** A passed-through
  GPU/VF without its guest driver shows in `lspci` but `nvidia-smi`
  fails/absent. Install guest driver *after* passthrough works
  (Step 12 order), except the vGPU license client config which can
  be pre-baked into templates (Step 10 note).
- **One host branch governs all vGPU guests.** vGPU guest driver must
  match the host driver branch (branch rule 4 below). Whole-GPU guests (B) may
  run a different supported branch, but keeping one branch everywhere
  simplifies updates — customize only with a recorded reason.
- **Open kernel modules are the server default** for Jobs A/B where
  NVIDIA supports the GPU (current datacenter GPUs). **Open ≠ vGPU
  guest driver:** Job C guests never use open DKMS; they use the AI
  Enterprise vGPU guest driver. Plan-A hosts additionally install
  the matched vGPU host component (4.2 note). Never mix open +
  proprietary kernel modules on one host.

Decision matrix by GPU plan:

| GPU plan | Host installs | VM receives | Guest installs | License |
|---|---|---|---|---|
| A: MIG-on, instances → VMs (preferred slicing) | A: server/open branch (+ vGPU host component) | VF per VM | C: AI Enterprise vGPU + `nvidia-gridd` | AI Enterprise required |
| B: MIG-off, whole PF → VM | A only if another GPU is MIG-on or host compute needed; bound PF needs none | PF | B: server/open | None |
| C: MIG inside one whole-GPU guest (license-free slicing) | as B | PF | B in guest, then MIG created *inside* guest; containers use guest MIG devices | None |

If plan row A has no AI Enterprise license, do not promise MIG VMs:
fall back to plan C (whole PF to one VM, MIG inside guest) or plan B
(one VM per GPU). Record chosen rows for every GPU in Step 0.

How to pick the branch:

1. Confirm GPU(s) supported by the branch in NVIDIA docs for your
   distro/kernel (datacenter driver matrix).
2. Pick **one** current production branch for host (A), server/open
   modules where supported; never mix open + proprietary on one host.
3. Whole-GPU guests (B): same branch by default.
4. vGPU guests (C): guest driver version from the matched vGPU
   release for the host branch; host component is the NVIDIA vGPU
   host driver package for that branch.
5. CUDA (D): toolkit version ≤ driver's CUDA version shown by
   `nvidia-smi` header; container toolkit installed only where
   containers run.

Confirm before install: Step 0 driver rows filled, plan A/B/C per GPU
chosen, licensing for A rows confirmed or plan changed.

### 4.2 Install host driver (Job A) — pinned server driver, no auto-install

**Never use auto driver selection** (distro auto-install commands or
desktop recommended-driver picks). Auto-selection can choose a desktop
branch, mix open/proprietary modules, or change branch on upgrade and
break MIG/vGPU matching. Install **one pinned server branch** with
its dependencies, kernel headers, Fabric Manager and persistence
daemon, then hold it against upgrades.

Package set (all must match the same branch `<branch>`):

| Package (Ubuntu/Debian names) | Purpose | Required? |
|---|---|---|
| `nvidia-driver-<branch>-open` (open driver meta-package) | Open kernel modules + user-space (`nvidia-smi`, NVML) | **Yes** (Job A) |
| `linux-headers-$(uname -r)`, `build-essential`, `dkms` | Build kernel modules for current/future kernels | **Yes** |
| `nvidia-fabricmanager-<branch>` | NVLink/NVSwitch fabric init on fabric GPUs | **Yes when fabric-connected** |
| `nvidia-persistenced` | Keeps driver initialized on host | Recommended |
| `nvidia-utils-<branch>` | `nvidia-smi` tools (usually via meta-package) | Yes (via meta) |
| CUDA toolkit / `libnvidia-ml-dev` (Job D) | Only where host CUDA work compiles/runs | Only where needed |

Pre-checks:

```bash
uname -r
cat /etc/os-release | head -3
mokutil --sb-state 2>/dev/null || true   # Secure Boot?
lspci -Dnn | grep -i nvidia
lsmod | grep nouveau || echo "nouveau not loaded"
dpkg -l | grep -E "nvidia|fabricmanager" || echo "no nvidia packages yet"
```

Remove any previous/mixed driver first (stop GPU workloads per
Step 5 before purging):

```bash
sudo apt purge -y 'nvidia-*' 'libnvidia-*'   # only if wrong/mixed set present
```

Blacklist `nouveau` before installing:

```bash
sudo tee /etc/modprobe.d/blacklist-nouveau.conf >/dev/null <<'EOF'
blacklist nouveau
options nouveau modeset=0
EOF
sudo update-initramfs -u   # Ubuntu/Debian; RHEL family: sudo dracut --force
```

Dependencies first, then pinned driver (Ubuntu/Debian; substitute
your `<branch>` everywhere — never bare unversioned driver names.
Use `-open` meta-package; do NOT mix `nvidia-driver-<branch>` (proprietary)
with `nvidia-open-kernel-modules-<branch>` — they conflict):

```bash
sudo apt update
sudo apt install -y linux-headers-$(uname -r) build-essential dkms
sudo apt install -y nvidia-driver-<branch>-open
sudo apt install -y nvidia-fabricmanager-<branch>
sudo apt install -y nvidia-persistenced
sudo systemctl enable nvidia-persistenced nvidia-fabricmanager 2>/dev/null || true
```

RHEL family: distro/NVIDIA repo names differ — install
`kernel-devel-$(uname -r) gcc make dkms` first, then same-branch
server driver + open modules + `nvidia-fabricmanager-<branch>` +
`nvidia-persistenced`, enable services. `.run` server installer only
if distro packages unavailable: stop services it names, same pinned
branch.

**vGPU host exception (plan A only):** MIG VMs (Job C) also need the
NVIDIA vGPU **host** driver component from the matched vGPU release
for `<branch>`, installed per NVIDIA vGPU host docs. Do not substitute
the plain server package and hope MIG VFs work in guests. Record in
Step 0 which host component was installed. Plans B/C hosts use the
plain server/open set above.

Hold branch against surprise upgrades:

```bash
apt-mark hold nvidia-driver-<branch>-open nvidia-fabricmanager-<branch>
```

Secure Boot: if enabled and module load fails, enroll the MOK key
DKMS provides (`mokutil --import /var/lib/dkms/mok.key` pattern per
distro docs, confirm in MOK manager) or disable Secure Boot by
recorded policy. Never proceed with mixed/half-loaded modules.

Reboot, then start fabric before persistence:

```bash
sudo systemctl start nvidia-fabricmanager
sudo systemctl start nvidia-persistenced
systemctl is-active nvidia-fabricmanager nvidia-persistenced
```

Verify host driver (before any VFIO binding):

```bash
nvidia-smi
nvidia-smi -L
nvidia-smi --query-gpu=index,name,driver_version --format=csv
nvidia-smi --query-gpu=index,pci.bus_id,name --format=csv
dkms status | grep nvidia
lspci -Dnn | grep -i nvidia
```

Expected: every planned PF lists; version = pinned `<branch>`;
modules are **open** flavor; CUDA header ≥ planned toolkit (Job D);
Fabric Manager active (or cleanly not-required, non-fabric GPUs).
Record index→BDF + branch + module flavor into Step 0.

**Customize:** `<branch>`, RHEL package names, Fabric Manager
required/not-required, Secure Boot policy, hold policy, persistence
mode (`nvidia-smi -pm 1`) only when host owns GPUs long-term.

Expected after install: pinned server/open host driver present.
**No guest has a driver yet** — guest installs in Step 12. Template
VMs (Step 10) must have *no* NVIDIA guest driver baked unless a
dedicated `gpu-template` (Job B clones only, never Job C guests).

Confirm: `nvidia-smi` clean on all host-visible GPUs, branch recorded.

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
(`--disk path=...,bus=virtio` at install, Step 12).

Best practice: one pool per purpose (`default` for VMs, separate pool
for ISOs/templates), `autostart` on every pool guests depend on, never
place VM disks on the OS root partition if a data volume exists.

Confirm: pool active + autostart, image readable by libvirt
(`virsh pool-refresh` shows it).

---

## 6. Host network, routing, and gateway configuration

Design: **the host is the only router and gateway for all VMs.**
VMs live on host-local NAT bridges (`virbr0`, …). The host forwards
NAT traffic from those bridges out its single uplink. Guests never
get a LAN IP, LAN MAC exposure, or a routed path off-host except
through host NAT. This section configures the host side; Step 9
configures the libvirt networks and guest side.

```
upstream LAN / internet
        |
   <gateway>  (upstream router)
        |
   eno1  <host-ip>   ← host management + NAT egress (ONLY physical NIC path)
   host OS: routing, NAT MASQUERADE, firewall FORWARD policy, DNS
        |
   virbr0 192.168.122.1  ← guest gateway (host end of NAT bridge)
        |
   tap0/tap1 …  VM NICs (guest MACs exist only east of virbr0)
```

### 6.1 Inventory current host networking

```bash
ip -br link
ip -br addr
ip route
ip neigh show dev <uplink>
cat /etc/resolv.conf
```

Record uplink name, host IP/prefix, default gateway, DNS from Step 0.
Expected before changes: one default route via `<gateway>` on uplink.

### 6.2 Configure uplink IP, gateway, DNS (persistent)

Ubuntu netplan example (`/etc/netplan/99-gide.yaml`). The host keeps
its IP directly on the uplink NIC — **no host bridge `br0` is created
in this design** (a bridge would expose guests; see Step 9):

```yaml
network:
  version: 2
  ethernets:
    eno1:
      dhcp4: false
      addresses: [<host-ip>/<prefix>]
      routes:
        - to: default
          via: <gateway>
      nameservers:
        addresses: [<dns1>, <dns2>]
```

Apply and verify:

```bash
sudo netplan apply
ip -br addr show <uplink>
ip route
ping -c2 <gateway>
ping -c2 <dns1>
```

RHEL family: same values via NetworkManager, e.g.
`nmcli con mod <uplink-conn> ipv4.method manual ipv4.addresses <host-ip>/<prefix> ipv4.gateway <gateway> ipv4.dns "<dns1> <dns2>"`
then `nmcli con up <uplink-conn>`.

**Customize:** NIC name, static IP vs DHCP reservation (then delete
`addresses/routes` and set `dhcp4: true` — record the reserved IP),
multiple DNS, IPv6 (`dhcp6`/`addresses` + `routes` with `to: default`
v6; keep VM NAT IPv4-only unless Step 9 network defines v6), MTU
(`mtu:` must match switch path), bond (`bond0` LACP — switch ports
must match), VLAN on uplink (`eno1.100` subinterface becomes the
uplink; host IP moves there, everything else unchanged).

### 6.3 Enable host forwarding (guest ↔ uplink via host kernel)

NAT needs forwarding between `virbr*` and uplink:

```bash
cat /proc/sys/net/ipv4/ip_forward                 # expect 1 after below
echo 'net.ipv4.ip_forward=1' | sudo tee /etc/sysctl.d/99-gide-forward.conf
sudo sysctl -p /etc/sysctl.d/99-gide-forward.conf
```

IPv6 guests (only if Step 9 network is dual-stack):
`net.ipv6.conf.all.forwarding=1` the same way.

**Customize:** persist via `/etc/sysctl.d/` (above) vs distro network
service; never set forwarding without the firewall rules in 6.4.

### 6.4 Host firewall + NAT policy (the enforcement point)

libvirt creates NAT MASQUERADE + FORWARD rules when the `default`
network starts (Step 9). Verify and, if your firewall is strict,
make the policy explicit. Ubuntu `ufw` example:

```bash
sudo ufw allow <ssh-port>/tcp                 # host management only
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw route allow in on virbr0 out on <uplink>
sudo ufw route allow in on <uplink> out on virbr0   # only established/related return is handled by conntrack; keep this only if your policy requires bidirectional route rules — test after Step 9
sudo ufw enable
sudo ufw status numbered
```

RHEL firewalld equivalent: add `virbr0`/`virt` zone policy allowing
forwarding to the uplink zone, `firewall-cmd --permanent --zone=...`.

Rules that must hold (check, do not assume):

```bash
sudo iptables -t nat -L POSTROUTING -n   # MASQUERADE for NAT subnet on uplink
sudo iptables -L FORWARD -n -v
virsh net-dumpxml default                # <forward mode='nat'/>
```

Expected policy:

- Guest → uplink: allowed, NATed (source becomes host IP/MAC).
- Uplink → guest: **denied by default** except established replies
  and explicit published ports (Step 9, DNAT on host).
- Guest → host (`virbr0` gateway IP): allowed for DHCP/DNS/gateway
  services the network defines; host SSH on virbr IP only if you
  intentionally expose it (default: no).
- Guest ↔ guest (same NAT bridge): allowed by bridge/forward rules
  inside host; guest ↔ guest on different virbr networks: denied
  unless you add explicit host routes (6.5).

**Customize:** firewall tool (ufw/firewalld/nftables), SSH/Cockpit
ports, whether guests may reach host virbr IP services. If libvirt
NAT rules conflict with a strict ufw policy, prefer libvirt-managed
rules + `ufw route allow` lines above over hand-written iptables
MASQUERADE (which libvirt will duplicate/conflict with).

### 6.5 Host routes for guests (read this before adding any route)

Routes fall into three classes. Only the first two are used here.

1. **Host default route** (`ip route`): via `<gateway>` on uplink.
   Carries host traffic + all NATed guest egress. One default route.
2. **Guest-subnet local routes**: libvirt installs
   `192.168.122.0/24 dev virbr0` when the network starts. Guests
   reach each other through the bridge; the host reaches guests via
   that route. Do not add static routes for guest subnets on the
   uplink or upstream router.
3. **Forbidden**: any route advertising a guest subnet/IP off-host,
   any `ip route add ... dev <uplink>` toward guest IPs, any upstream
   router route pointing guest ranges at the host. Those expose VMs
   to the network and violate this design.

Inter-network guest communication (VM on `virbr0` ↔ VM on `virbr1`):
denied by default. To allow deliberately, add a host FORWARD rule
between the two bridges and a guest-side route via the respective
virbr gateway — record it in Step 0. Default: keep denied.

Verify routing matrix:

```bash
ip route get <guest-ip>          # via virbr0 (local), NOT via uplink
ip route get <gateway>           # via uplink
ip route get 8.8.8.8             # via uplink (host egress path)
# from a guest: traceroute first hop = guest gateway = host virbr IP
```

### 6.6 DNS path for guests

Guests use the libvirt network DNS (host `virbr` IP forwards/authoritative
per `net-dumpxml`) or a guest-configured resolver reachable through
the host. Outbound DNS from guests egresses via NAT like any traffic.

**Customize:** guest DNS = `<virbr-gateway>` (default, follows host
forwarding) vs explicit public/upstream resolver IP in guest
`resolv.conf`/`systemd-resolved` (still egresses via host NAT; host
firewall must allow UDP/TCP 53 guest→uplink if you block it).
Never point guest DNS at a LAN-internal resolver that requires LAN
reachability — that forces guest-to-LAN paths this design forbids;
use host forwarder instead.

### 6.7 Verify host-as-gateway before any VM exists

```bash
virsh net-info default           # after Step 9 defines it; record now if already present
ip -br addr                      # uplink + virbr0 have the planned IPs
ip route
sysctl net.ipv4.ip_forward
curl -I https://<test-url>       # host egress works
```

Confirm: host reaches gateway/internet; no bridge `br0` carries a
host IP for guests; forwarding=1; Step 0 network values match reality.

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

## 9. VM networks: NAT only, everything through the host

**Rule:** every VM NIC is `<interface type='network'>` on a libvirt
NAT network (`default`/`virbr0` or your custom NAT network). No
`type='bridge'`, no `type='hostdev'` NIC, no routed guest subnet.
All communication — guest→internet, published inbound services,
guest↔guest, guest access to host services — traverses the host
(its virbr gateway, NAT, firewall, proxies). Guest MACs and guest
IPs never exist on any physical network.

| Traffic | Path | Applies |
|---|---|---|
| Guest → internet/LAN host | guest → virbr → host NAT (src=host) → uplink | outbound updates, APIs |
| LAN/internet → published guest service | → host published port → DNAT/reverse-proxy on host → guest | only ports listed in Step 0 |
| Guest ↔ guest, same NAT network | via virbr bridge (host-local) | same subnet |
| Guest ↔ guest, different NAT networks | denied unless explicit host FORWARD+routes (6.5) | default deny |
| Guest → host services | guest → virbr gateway IP (DHCP/DNS; SSH only if opened) | management |
| Host → guest (admin) | host local route via virbr (6.5), no LAN hop | console/SSH from host |

### 9.1 Create/verify the NAT network (host side)

Option A — built-in `default` (virbr0, 192.168.122.0/24):

```bash
virsh net-info default
virsh net-dumpxml default       # expect <forward mode='nat'/>, <bridge name='virbr0'>
virsh net-start default         # if not active
virsh net-autostart default
ip -br addr show virbr0         # expect 192.168.122.1/24 (or your <ip>)
ip route | grep virbr0
```

Option B — custom NAT network (separate subnet/bridge per group):

```bash
virsh net-define .gide-tmp/nat-<group>.xml
virsh net-autostart nat-<group>
virsh net-start nat-<group>
virsh net-dumpxml nat-<group>
rm .gide-tmp/nat-<group>.xml
```

Network XML shape (edit inside repo, delete after define):

```xml
<network>
  <name>nat-<group></name>
  <forward mode='nat'/>
  <bridge name='virbr-<n>' stp='on' delay='0'/>
  <ip address='<gateway-ip>' netmask='<netmask>'>
    <dhcp>
      <range start='<dhcp-start>' end='<dhcp-end>'/>
      <host mac='<guest-mac>' ip='<reserved-guest-ip>'/>
    </dhcp>
  </ip>
</network>
```

**Customize:** network name, bridge (`virbr0` default; `virbr1+` per
group — one bridge per subnet), subnet/gateway/DHCP range (must not
overlap uplink subnet or other virbr subnets; record in Step 0),
DHCP host reservations per guest MAC/IP, DNS forwarder
(`<dns enable='yes'/>` + upstream), MTU (`<mtu size='9000'/>` only
if host uplinks + guests use jumbo end-to-end inside NAT).

Verify NAT + firewall together (Step 6.4):

```bash
sudo iptables -t nat -L POSTROUTING -n | grep MASQUERADE
sudo iptables -L FORWARD -n -v
sysctl net.ipv4.ip_forward
```

### 9.2 Guest side: NIC + addressing via host only

Domain NIC (every VM, no exceptions):

```xml
<interface type='network'>
  <mac address='<guest-mac>'/>
  <source network='<nat-network-name>'/>
  <model type='virtio'/>
</interface>
```

- `<guest-mac>`: stable locally administered `52:54:00:xx:xx:xx`
  per VM (safe: never leaves host under NAT). Record per VM.
- Guest IP: DHCP from the NAT network, or static inside guest
  within the NAT subnet. Never a LAN-subnet IP.
- Guest default gateway: `<gateway-ip>` (host virbr IP, e.g. `.1`).
- Guest DNS: `<gateway-ip>` (host forwarder) by default — see 6.6.
  Public resolvers only as guest config; traffic still egresses via host NAT.

Check on host after guest starts:

```bash
virsh domiflist <vm>
virsh net-dhcp-leases <nat-network>
bridge fdb show br <virbr>
```

### 9.3 Outbound (guest → anywhere)

Works by NAT (9.1). No guest route changes needed: guest default →
host virbr gateway → host default route → `<gateway>` (6.5).

Verify from guest + host proof:

```bash
# in guest: ip route (default via <gateway-ip>); curl -I https://<test-url>
# on host during guest traffic:
sudo tcpdump -i <uplink> -e -nn   # source MAC/IP = host only
ip neigh show dev <uplink>        # host MAC only; guest MACs absent
```

### 9.4 Inbound published services (host-mediated only)

Unsolicited inbound to guests is denied. Publish per-service on the
host — pick one pattern per service, record in Step 0:

**Pattern A — libvirt DNAT port forward (simple TCP/UDP):**

```bash
virsh net-update <nat-network> add ip_forward <host-port> <guest-ip>:<guest-port> --live
virsh net-update <nat-network> add ip_forward <host-port> <guest-ip>:<guest-port> --config
# open the host port in host firewall (6.4) scoped as needed
```

Host now listens on `<host-port>`; upstream connects to host IP:port,
host DNATs to guest. Guest MAC/IP still never appear upstream.

**Pattern B — SSH through host (admin/access, no new listener):**

```bash
ssh -L <local-port>:<guest-ip>:<guest-port> <user>@<host-ip>
ssh -J <user>@<host-ip> <guest-user>@<guest-ip>   # guest IP reachable only via host jump
```

**Pattern C — Host reverse proxy (HTTP/HTTPS services, preferred):**

Host nginx/haproxy/Caddy terminates TLS on host IP:443 (host cert),
proxies to `<guest-ip>:<guest-port>` over virbr. Customize: upstream
name/IP (use guest NAT IP), timeouts, headers. Guest sees host
proxy as client; LAN sees only host.

**Forbidden patterns:** bridged NIC, routed guest subnet, SR-IOV
NIC VF, VLAN to guest, upstream router port/NAT directly to guest IP
(guest IP is unroutable off-host by design).

Verify each published service end-to-end from LAN side:
connect to host IP:port → correct guest service responds;
`tcpdump` on uplink shows host MAC/IP only.

### 9.5 Guest↔guest and guest↔host rules

- Same NAT network: guests talk via bridge; host reaches guests via
  virbr route. Customize: static reservations so IPs stay predictable.
- Different NAT networks: denied. To allow: host FORWARD rule between
  virbr bridges (6.5) + guest routes via each virbr gateway. Record
  and test; default keep denied.
- Guest→host: only services bound on virbr gateway IP (DHCP/DNS by
  libvirt; SSH/Cockpit on virbr IP only if you intentionally bind
  them there — default host SSH binds uplink/all, firewall scopes it).
  Customize host service listen addresses (`sshd_config ListenAddress`,
  nginx `listen`) so admin services are not accidentally LAN-published
  to guests beyond intent.

### 9.6 What remains visible / limits

- Upstream sees: host MAC, host IP, host ports (published), traffic
  volume/timing. Never guest MAC/IP/hostname at L2/L3.
- Host admin sees everything on virbr (`bridge fdb`, dumps): hiding
  is from the network, not from host root.
- Payload-embedded MAC/IP (mDNS/LLMNR/discovery, some protocols)
  can leak inside payloads over NAT — disable in guest if required.
  NAT forwards payloads; it does not rewrite application data.

Forbidden NIC check (must return empty for every VM):

```bash
for d in $(virsh list --name --state-running); do
  virsh dumpxml "$d" | grep -A2 "<interface" | grep -E "type='(bridge|hostdev)'" && echo "VIOLATION: $d"
done
virsh dumpxml <vm> | grep -E "type='(bridge|hostdev)'"   # NICs only — GPU hostdev (Step 12) is expected, network hostdev is not
```

---

## 10. Template (golden image) preparation

Build one clean VM, install OS + base tools, generalize, clone from it.

1. Create/install a base VM with **no GPU passthrough**, NAT network
   (Step 9) so updates work through host NAT. Install OS, security updates, SSH key,
   `cloud-init` if your guests use it, guest agents (`qemu-guest-agent`).
   Install **no NVIDIA guest driver** in the base template (Step 4.1):
   clones get Job B/C per VM in Step 12. Only a dedicated
   `gpu-template` (whole-GPU clones only) may bake Job B.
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

No workload may own a target GPU during this step (stop GPU workloads
before toggling MIG).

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
Step 13), disk size (Step 10 clone size), NAT network + guest MAC/IP per VM (Step 9),
guest MAC (stable `52:54:00:…`, host-local under NAT, Step 9),
autostart on/off, UEFI vs BIOS (`<os><type machine="q35">` + OVMF
firmware paths from Step 4 distro), graphics (VNC/SPICE/none).

Guest drivers after first GPU boot — install **inside the guest**
matching its plan row (Step 4.1). Order per VM:

1. Shut VM down, confirm hostdev source + `vfio-pci` binding (above).
2. Start VM **without** expecting CUDA yet; confirm in guest:
   `lspci | grep -i nvidia` shows the device.
3. Install the correct guest driver (below), reboot guest.
4. Verify `nvidia-smi` in guest (below). Fix branch/type mismatch
   before installing CUDA/containers.

**Whole-GPU guest (Jobs B / plan B or C)** — pinned server branch,
no auto-install (same rule as 4.2):

```bash
# Inside guest:
sudo apt purge -y 'nvidia-*' 2>/dev/null || true   # if wrong/mixed set present
sudo apt install -y linux-headers-$(uname -r) build-essential dkms
sudo apt install -y nvidia-driver-<branch>-open
sudo apt install -y nvidia-fabricmanager-<branch>   # only if guest got fabric GPUs
sudo apt-mark hold nvidia-driver-<branch>-open
sudo systemctl start nvidia-fabricmanager 2>/dev/null || true
sudo reboot
nvidia-smi                        # expect full supported GPU
```

Remove any conflicting/mixed driver packages in this guest first
(`dpkg -l | grep nvidia`); keep exactly the pinned server set.
RHEL guests: dnf equivalents with same branch.
Plan C only: after Job B verifies, run MIG commands *inside* this
guest (`nvidia-smi -mig 1`, `-cgi … -C`) and attach guest MIG devices
to containers/workloads in the guest. Host stays MIG-off for this GPU.

**MIG VF guest (Job C / plan A)** — AI Enterprise vGPU, license required:

```bash
# Inside guest, from the NVIDIA vGPU guest driver package matching
# the HOST branch (Step 4.1). Do NOT use distro auto-install / open here.
# Generic sequence; exact package names per NVIDIA vGPU docs:
sudo systemctl stop nvidia-gridd 2>/dev/null || true
# install <vgpu-guest-driver-package> for host branch <branch>
sudo systemctl enable --now nvidia-gridd   # license client checkout
sudo reboot
nvidia-smi                        # expect ONLY this MIG profile/device
cat /var/log/nvidia-gridd.log 2>/dev/null || journalctl -u nvidia-gridd --no-pager | tail -20
```

Configure the license server/token per NVIDIA licensing docs
(`gridd.conf` license server) before expecting full entitlement;
without it the guest runs evaluation/limited. Never install Job B
packages into a Job C guest — remove conflicting
`nvidia-driver`/open DKMS first.

**CUDA / containers (Job D)** — only after guest `nvidia-smi` passes:

```bash
nvidia-smi   # read CUDA Version in header first
# install toolkit ≤ that version, or container toolkit in guest/host
# where containers actually run; verify: nvcc --version / docker run … nvidia-smi
```

**Customize:** guest branch (= host branch for C; = host branch
default for B), license server address/token, CUDA major version,
persistenced in guest (`nvidia-persistenced` service).

Verify in guest: whole-GPU shows full GPU; MIG guest shows only its
assigned MIG instance/profile; `lspci` present in both.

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
| Change NIC network/MAC/IP | detach/attach NAT interface (Step 9.2) or XML edit + define; reservation via DHCP host entry (9.1) |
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
4. Start NAT networks (autostart in Step 9); then start VMs (or let autostart run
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
