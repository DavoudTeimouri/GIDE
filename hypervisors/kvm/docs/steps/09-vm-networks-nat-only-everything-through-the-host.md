## 9. VM Networks: NAT Only, Everything Through the Host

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

### 9.1 Create/Verify the NAT Network (Host Side)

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

### 9.2 Guest Side: Nic + Addressing via Host Only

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

### 9.3 Outbound (Guest → Anywhere)

Works by NAT (9.1). No guest route changes needed: guest default →
host virbr gateway → host default route → `<gateway>` (6.5).

Verify from guest + host proof:

```bash
# in guest: ip route (default via <gateway-ip>); curl -I https://<test-url>
# on host during guest traffic:
sudo tcpdump -i <uplink> -e -nn   # source MAC/IP = host only
ip neigh show dev <uplink>        # host MAC only; guest MACs absent
```

### 9.4 Inbound Published Services (Host-mediated Only)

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

### 9.5 Guest↔guest and guest↔host Rules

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

### 9.6 What Remains Visible / Limits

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
