"""libvirt domain XML builder: q35 + vfio hostdev + virtio NAT NIC.
Everything is pure string building so examples/tests need no host."""
import xml.etree.ElementTree as ET

from gide_core.vfio import libvirt_address, normalize_bdf
from hypervisors.kvm.network import vm_mac


def hostdev_xml(source_bdf):
    return (
        '    <hostdev mode="subsystem" type="pci" managed="no">\n'
        '      <driver name="vfio"/>\n'
        f'      <source><address {libvirt_address(source_bdf)}/></source>\n'
        '      <rom bar="off"/>\n'
        "    </hostdev>"
    )


def nic_xml(mac):
    return (
        '    <interface type="network">\n'
        f'      <mac address="{mac}"/>\n'
        "      <source network=\"default\"/>\n"
        '      <model type="virtio"/>\n'
        "    </interface>"
    )


def domain_xml(vm, cfg):
    gpu = next(g for g in cfg["gpus"] if int(g["index"]) == int(vm["gpu_index"]))
    src_bdf = vm.get("vf_bdf") or gpu["bdf"]  # mig-vgpu: VF; vfio-full: PF
    if vm.get("gpu_type") == "mig-vgpu" and not vm.get("vf_bdf"):
        raise ValueError(f"{vm['name']}: mig-vgpu VM needs vf_bdf (SR-IOV VF of the MIG instance)")
    mac = vm_mac(vm["name"], vm.get("mac", ""))
    meta = (
        f"<gide:gpu index=\"{gpu['index']}\" type=\"{vm.get('gpu_type','')}\" "
        f"profile=\"{vm.get('mig_profile','')}\" slot=\"{vm.get('mig_slot',0)}\" "
        f"source=\"{normalize_bdf(src_bdf)}\"/>"
    )
    return f"""<domain type="kvm">
  <name>{vm["name"]}</name>
  <memory unit="MiB">{int(vm["memory_mb"])}</memory>
  <vcpu placement="static">{int(vm["cpus"])}</vcpu>
  <metadata>
    <gide:gpu-info xmlns:gide="https://davoudteimouri.github.io/GIDE">
      {meta}
    </gide:gpu-info>
  </metadata>
  <os>
    <type arch="x86_64" machine="q35">hvm</type>
    <firmware>/usr/share/OVMF/OVMF_CODE_4M.fd</firmware>
  </os>
  <cpu mode="host-passthrough"/>
  <features><acpi/><apic/></features>
  <devices>
    <emulator>/usr/bin/qemu-system-x86_64</emulator>
    <disk type="file" device="disk">
      <driver name="qemu" type="qcow2"/>
      <source file="{vm["disk"]}"/>
      <target dev="vda" bus="virtio"/>
    </disk>
    <graphics type="vnc" port="-1" autoport="yes"/>
    <console type="pty"/>
{nic_xml(mac)}
{hostdev_xml(src_bdf)}
  </devices>
</domain>
"""


def validate(xml_text):
    """Returns list of problems (empty == valid)."""
    problems = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        return [f"XML parse error: {exc}"]
    if root.findtext("os/type") is None or "q35" not in (root.find("./os/type").get("machine") or ""):
        problems.append("machine type is not q35")
    for hd in root.iter("hostdev"):
        if hd.get("managed") != "no":
            problems.append("hostdev managed!=no (GIDE owns vfio binding)")
        drv = hd.find("./driver")
        if drv is None or drv.get("name") != "vfio":
            problems.append("hostdev driver != vfio")
    for iface in root.iter("interface"):
        if iface.get("type") != "network":
            problems.append("interface type != network (expected NAT default)")
        src = iface.find("./source")
        if src is None or src.get("network") != "default":
            problems.append("interface source network != default")
    return problems
