"""NAT network checks. Default libvirt NAT already hides guest MACs from
the physical network: guest frames hit virbr0, host MASQUERADE rewrites
src IP+MAC to uplink values. These helpers verify that live state."""
import hashlib
import re
import subprocess


def run(argv):
    try:
        p = subprocess.run(argv, capture_output=True, text=True)
        return p.stdout
    except OSError:
        return ""


def vm_mac(vm_name, explicit=""):
    if explicit:
        return explicit.lower()
    h = hashlib.sha256(vm_name.encode()).hexdigest()
    return f"52:54:00:{int(h[0:2],16)&0x3f:02x}:{h[2:4]}:{h[4:6]}".lower()


def parse_net_info(text):
    out = {}
    for line in text.splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            out[k.strip().lower()] = v.strip()
    return out


def masquerade_present(nat_text, subnet="192.168.122.0/24"):
    return "MASQUERADE" in nat_text and subnet in nat_text


def guest_macs_on_bridge(bridge_fdb_text, bridge="virbr0"):
    macs = set()
    for line in bridge_fdb_text.splitlines():
        parts = line.split()
        if "dev" in parts and parts[parts.index("dev") + 1] == bridge and len(parts) > 1:
            macs.add(parts[0].lower())
    return sorted(macs)


def net_checks(cfg, runner=run):
    net = cfg.get("network", {})
    name = net.get("name", "default")
    subnet = net.get("subnet", "192.168.122.0/24")
    bridge = net.get("bridge", "virbr0")
    checks = []
    info = parse_net_info(runner(["virsh", "net-info", name]))
    checks.append((f"net {name} active", info.get("active", "").lower() == "yes"))
    checks.append((f"net {name} autostart", info.get("autostart", "").lower() == "yes"))
    nat = runner(["iptables", "-t", "nat", "-L", "POSTROUTING", "-n"])
    checks.append((f"MASQUERADE for {subnet}", masquerade_present(nat, subnet)))
    checks.append((f"bridge {bridge} exists", bool(runner(["ip", "link", "show", bridge]))))
    return checks


def check_lines(cfg, runner=run):
    return [f"[{'OK' if ok else 'FAIL'}] {label}" for label, ok in net_checks(cfg, runner)]
