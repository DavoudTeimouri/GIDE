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
