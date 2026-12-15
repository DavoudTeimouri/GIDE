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
Step 13), disk size (Step 10 clone size), NAT network + guest MAC/IP per VM (Step 9),
guest MAC (stable `52:54:00:…`, host-local under NAT, Step 9),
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
- [ ] `nvidia-smi` lists all GPUs; VFIO modules load.
- [ ] MIG-off: `Disabled` + PF on `vfio-pci`. MIG-on: `Enabled` +
      instances via `-C` + each VF on `vfio-pci`.
- [ ] Networks: NAT active/autostart; ip_forward=1, MASQUERADE present (6.3–6.4).
- [ ] No VM has bridge/hostdev NIC or LAN IP; guest default via virbr gateway.
- [ ] Template clones distinct keys/hostnames; NAT works pre-GPU.
- [ ] Each VM: one GPU source, `managed="no"`, guest `nvidia-smi` correct.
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
| Guest driver fails | VFIO vs vGPU driver type/branch mismatch (12) |
| Guest MAC/IP seen on LAN | bridge/hostdev NIC or routed guest subnet — remove, NAT-only (6.5, 9) |
| Guest cannot reach internet | ip_forward (6.3), MASQUERADE/FORWARD (6.4), guest gateway/DNS (9.2) |
| Published port dead | DNAT/proxy + host firewall (9.4); guest binds NAT IP |
| Broken after reboot | Repeat Step 14 in order |
| Remote virsh fails | `libvirt` group, SSH key, socket URI (7) |

Automation (Ansible/scripts) comes after this guide is confirmed
end-to-end on the target host. Until then: text commands only.
