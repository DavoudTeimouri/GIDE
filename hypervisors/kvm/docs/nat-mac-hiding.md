# NAT networking: guest MAC never leaves the host

## Requirement

VMs use NAT, and VM MAC addresses must not be exposed to the physical
network.

## How it works (libvirt `default` network)

```
 guest (virtio NIC, MAC 52:54:00:..)
   |  frames on tap interface, source MAC = guest MAC
   v
 virbr0 192.168.122.1    <- last place guest MAC exists on the wire
   |  host routing + iptables MASQUERADE (POSTROUTING)
   v
 host NIC (source IP = host IP, source MAC = host MAC)
   |
 physical network: sees ONLY host IP + host MAC
```

libvirt's `default` network (`virsh net-dumpxml default`) already creates
`virbr0`, DHCP/DNS for `192.168.122.0/24`, and the MASQUERADE rule. GIDE
does not reinvent NAT: it attaches every VM NIC to `default`, pins a stable
guest MAC in the domain XML, and verifies the live rules with
`python3 hypervisors/kvm/gide_kvm.py net check` (net active/autostart, MASQUERADE present,
bridge present).

Guest MAC choice:
- Unset in config -> GIDE derives a stable locally-administered MAC from
  the VM name (`52:54:00:…`, sha256-based). Stable across redefines, so
  guest interface naming / `netplan` MAC-match rules keep working.
- Set in config (`nic.mac` / `mac:`) -> used verbatim (normalized lower-case).
  Safe to pin: under NAT it never appears upstream.

## What this hides, and what it does not

| Hidden from physical network | NOT hidden |
|---|---|
| Guest MAC addresses (all VMs collapse to host MAC) | Host MAC/IP (by design — that is the NAT identity) |
| Guest private IPs `192.168.122.x` | Payload content (TLS/metadata visible to middleboxes as usual) |
| Guest hostnames in DHCP/DNS chatter on L2 | MAC/IP embedded **inside** payloads (mDNS, LLMNR, some discovery protocols, SMB/WINS broadcasts from guest) — disable those services in guest if L2/payload privacy matters |
| VM count / topology inference from MAC OUIs | Everything from the **host admin** — `bridge fdb`, `virsh domiflist`, tcpdump on `virbr0` all show guest MACs. Hiding is from the wire, not from root on host. |

Inbound access: NAT means no direct inbound connections. Options, in order
of preference:

1. `ssh -L` / `ssh -R` through the host (no rule changes).
2. Port forward: `virsh net-update default add ip_forward <port> <guest-ip>:<port>`
   (persistent form needs `--config`). Firewall the forwarded port on host.
3. Host proxy (nginx/haproxy) terminating on host, proxying to guest —
   preferable for HTTP services: guest IP/MAC stay inside, host owns TLS.

## Verification

```bash
python3 hypervisors/kvm/gide_kvm.py net check
virsh net-info default
sudo iptables -t nat -L POSTROUTING -n | grep MASQUERADE
bridge fdb show br virbr0        # guest MACs visible HERE only
ip neigh show dev <uplink>       # upstream router sees only host MAC
sudo tcpdump -i <uplink> -e -nn  # proof: every frame src = host MAC
```

Do **not** switch a VM to `bridge`/`hostdev` networking if MAC hiding is a
requirement — bridged guests put their real MAC on the physical LAN.
SR-IOV VF NICs have the same property. GIDE's domain builder only emits
`<interface type="network">` on `default`; `validate()` rejects anything else.
