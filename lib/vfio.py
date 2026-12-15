"""PCI BDF handling + vfio-pci binding (sysfs). Stdlib only."""
import os
import re

SYS = "/sys/bus/pci/devices"
DRIVERS = "/sys/bus/pci/drivers"


def normalize_bdf(bdf):
    """'00000000:18:00.0' | '18:00.0' | '0000:18:00.0' -> '0000:18:00.0'."""
    m = re.fullmatch(r"(?:([0-9a-fA-F]{1,8}):)?([0-9a-fA-F]{1,2}):([0-9a-fA-F]{1,2})\.([0-9a-fA-F])", str(bdf).strip())
    if not m:
        raise ValueError(f"bad BDF: {bdf!r}")
    domain = int(m.group(1), 16) if m.group(1) else 0
    return f"{domain:04x}:{int(m.group(2), 16):02x}:{int(m.group(3), 16):02x}.{int(m.group(4), 16):x}"


def bdf_parts(bdf):
    b = normalize_bdf(bdf)
    domain, bus, slot_fn = b.split(":")
    slot, fn = slot_fn.split(".")
    return domain, bus, slot, fn


def libvirt_address(bdf):
    d, bus, slot, fn = bdf_parts(bdf)
    return f'domain="0x{d}" bus="0x{bus}" slot="0x{slot}" function="0x{fn}"'


def driver_of(bdf, sys_root=SYS):
    link = os.path.join(sys_root, normalize_bdf(bdf), "driver")
    if not os.path.islink(link):
        return None
    return os.path.basename(os.path.realpath(link))


def virtfn_bdfs(pf_bdf, sys_root=SYS):
    """SR-IOV VFs of a PF, in virtfnN order. MIG instances appear here."""
    base = os.path.join(sys_root, normalize_bdf(pf_bdf))
    out = []
    n = 0
    while os.path.islink(os.path.join(base, f"virtfn{n}")):
        out.append(os.path.basename(os.path.realpath(os.path.join(base, f"virtfn{n}"))))
        n += 1
    return out


def iommu_group(bdf, sys_root=SYS):
    link = os.path.join(sys_root, normalize_bdf(bdf), "iommu_group")
    if not os.path.islink(link):
        return None
    return os.path.basename(os.path.realpath(link))


def bind_plan(bdf, driver):
    b = normalize_bdf(bdf)
    dev = f"{sys_path(b)}"
    return [
        f"echo {driver} > {dev}/driver_override",
        f"echo 1 > {dev}/remove",
        f"echo 1 > {dev}/rescan",
    ]


def sys_path(bdf, sys_root=SYS):
    return os.path.join(sys_root, normalize_bdf(bdf))


def bind_driver(bdf, driver, sys_root=SYS):
    """Rebind one PCI device to `driver`. Caller must stop GPU users first."""
    dev = sys_path(bdf, sys_root)
    with open(os.path.join(dev, "driver_override"), "w") as fh:
        fh.write(driver + "\n")
    if os.path.exists(os.path.join(dev, "driver", "unbind")) or os.path.islink(os.path.join(dev, "driver")):
        try:
            with open(os.path.join(dev, "driver", "unbind"), "w") as fh:
                fh.write(normalize_bdf(bdf) + "\n")
        except OSError:
            pass
    with open(os.path.join(dev, "remove"), "w") as fh:
        fh.write("1\n")
    with open(os.path.join(dev, "rescan"), "w") as fh:
        fh.write("1\n")
    drv_dir = os.path.join(DRIVERS if sys_root == SYS else os.path.join(sys_root, "..", "drivers"), driver)
    if os.path.isdir(drv_dir):
        with open(os.path.join(drv_dir, "bind"), "w") as fh:
            fh.write(normalize_bdf(bdf) + "\n")
