# GIDE: GPU Infrastructure Deployment Engine
# Ubuntu + KVM/libvirt + NVIDIA H200. Per-GPU MIG on/off, MIG instances as
# vGPU (SR-IOV VF) VMs or whole-GPU VFIO VMs, NAT networking (guest MAC
# never leaves host). Stdlib only. See README.md / docs/.

import argparse
import os
import subprocess
import sys

# Repo root on sys.path so `gide_core` + `hypervisors.kvm` import from any cwd.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))

from gide_core.config import gpu_by_index, load_config
from hypervisors.kvm.domain import domain_xml, validate as validate_domain
from gide_core.mig import apply_gpu_policy, list_profiles, plan_gpu_policy
from hypervisors.kvm.network import check_lines as net_check_lines, vm_mac
from gide_core.vfio import bind_plan, driver_of, normalize_bdf, virtfn_bdfs


def sh(argv, dry):
    print(("+ " if dry else "") + " ".join(argv))
    if not dry:
        p = subprocess.run(argv, capture_output=True, text=True)
        if p.stdout:
            print(p.stdout, end="")
        if p.returncode != 0:
            raise SystemExit(f"FAILED ({p.returncode}): {' '.join(argv)}\n{p.stderr}")


def require_privilege(dry):
    if dry:
        return
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return
    groups = set()
    try:
        import grp
        groups = {g.gr_name for g in grp.getgrall() if str(os.getuid()) in [str(x) for x in g.gr_mem]}
        groups |= {grp.getgrgid(g).gr_name for g in os.getgroups()}
    except Exception:
        pass
    if not ({"libvirt", "kvm", "sudo", "wheel"} & groups):
        raise SystemExit("need root or libvirt/kvm group membership (or use --dry-run)")


def load(args):
    return load_config(getattr(args, "config", "config.yaml"))


def cmd_plan(args):
    cfg = load(args)
    print("# GIDE plan (dry-run; nothing executed)\n")
    for g in cfg.get("gpus", []):
        print(f"## GPU {g['index']} bdf={g.get('bdf','?')} mig={g.get('mig')} mode={g.get('mode')}")
        try:
            profiles = list_profiles(int(g["index"])) if g.get("mig") else None
        except Exception:
            profiles = None
        for line in plan_gpu_policy(g, profiles):
            print("  " + line)
        if g.get("mode") == "vfio-full":
            for line in bind_plan(g["bdf"], "vfio-pci"):
                print("  " + line)
        elif g.get("mode") == "mig-vgpu":
            for inst in g.get("instances") or []:
                print(f"  # bind each VF from `ls -l /sys/bus/pci/devices/{normalize_bdf(g['bdf'])}/virtfn*` to vfio-pci")
            break_line = None
    print("\n## VMs (domain XML -> virsh define)")
    for vm in cfg.get("vms", []):
        xml = domain_xml(vm, cfg)
        problems = validate_domain(xml)
        print(f"- {vm['name']}: mac={vm_mac(vm['name'], vm.get('mac',''))} "
              f"gpu={vm.get('gpu_type')} profile={vm.get('mig_profile','-')} "
              f"src={'VF '+vm['vf_bdf'] if vm.get('vf_bdf') else 'PF'}"
              + (f"  PROBLEMS: {problems}" if problems else ""))
    print("\n## NAT network")
    print("  virsh net-start default && virsh net-autostart default  # host MASQUERADE hides guest MAC")


def cmd_check(args):
    cfg = load(args)
    ok = True
    print("## Host")
    try:
        with open("/proc/cmdline") as fh:
            cmdline = fh.read()
        iommu = ("iommu=on" in cmdline)
        print(f"[{'OK' if iommu else 'FAIL'}] kernel IOMMU cmdline ({cmdline.strip()})")
        ok &= iommu
    except OSError as exc:
        print(f"[FAIL] /proc/cmdline: {exc}")
        ok = False
    groups = [d for d in ("/sys/kernel/iommu_groups",) if os.path.isdir(d)]
    print(f"[{'OK' if groups else 'FAIL'}] IOMMU groups dir present")
    ok &= bool(groups)
    print("\n## GPUs vs config")
    for g in cfg.get("gpus", []):
        bdf = normalize_bdf(g["bdf"])
        drv = driver_of(bdf)
        want = "nvidia (PF kept on host)" if g.get("mig") else "vfio-pci"
        print(f"- GPU {g['index']} {bdf}: driver={drv} (want {want}) mig={g.get('mig')}")
    print("\n## NAT network")
    for line in net_check_lines(cfg):
        print(line)
        ok &= line.startswith("[OK]")
    print("\n## domain XML validation")
    for vm in cfg.get("vms", []):
        problems = validate_domain(domain_xml(vm, cfg))
        print(f"- {vm['name']}: {'OK' if not problems else problems}")
        ok &= not problems
    raise SystemExit(0 if ok else 1)


def cmd_mig_apply(args):
    cfg = load(args)
    dry = not args.yes
    require_privilege(dry)
    targets = cfg.get("gpus", [])
    if args.gpu is not None:
        targets = [g for g in targets if int(g["index"]) == args.gpu]
    for g in targets:
        print(f"## GPU {g['index']} mig={g.get('mig')} mode={g.get('mode')}")
        if dry:
            for line in plan_gpu_policy(g):
                print("  " + line)
            continue
        apply_gpu_policy(g)
        if g.get("mode") == "mig-vgpu":
            for vf in virtfn_bdfs(g["bdf"]):
                print(f"  VF {vf}: driver={driver_of(vf)} (bind to vfio-pci before vm define)")
        elif g.get("mode") == "vfio-full":
            for line in bind_plan(g["bdf"], "vfio-pci"):
                print("  " + line)


def cmd_bind(args):
    cfg = load(args)
    dry = not args.yes
    require_privilege(dry)
    gpu = gpu_by_index(cfg)[args.gpu]
    srcs = []
    if gpu.get("mode") == "mig-vgpu":
        srcs = [vm["vf_bdf"] for vm in cfg.get("vms", []) if int(vm["gpu_index"]) == args.gpu and vm.get("vf_bdf")]
        srcs += [b for b in virtfn_bdfs(gpu["bdf"]) if b not in srcs]
    else:
        srcs = [gpu["bdf"]]
    for bdf in srcs:
        print(f"## {normalize_bdf(bdf)} driver={driver_of(bdf)} -> vfio-pci")
        for line in bind_plan(bdf, "vfio-pci"):
            print("  " + line)
        if not dry:
            from gide_core.vfio import bind_driver
            bind_driver(bdf, "vfio-pci")


def cmd_vm_define(args):
    cfg = load(args)
    dry = not args.yes
    require_privilege(dry)
    vms = cfg.get("vms", [])
    if args.name:
        vms = [v for v in vms if v["name"] == args.name]
    for vm in vms:
        xml = domain_xml(vm, cfg)
        problems = validate_domain(xml)
        if problems:
            raise SystemExit(f"{vm['name']}: invalid domain XML: {problems}")
        path = f"/tmp/{vm['name']}.xml"
        with open(path, "w") as fh:
            fh.write(xml)
        print(f"## {vm['name']} mac={vm_mac(vm['name'], vm.get('mac',''))}")
        sh(["virsh", "define", path], dry)
        if vm.get("autostart") and not dry:
            sh(["virsh", "autostart", vm["name"]], dry)


def cmd_vm_start(args):
    cfg = load(args)
    dry = not args.yes
    require_privilege(dry)
    names = [args.name] if args.name else [v["name"] for v in cfg.get("vms", [])]
    for n in names:
        sh(["virsh", "start", n], dry)


def cmd_status(args):
    cfg = load(args)
    print("## GPUs")
    for g in cfg.get("gpus", []):
        bdf = normalize_bdf(g["bdf"])
        print(f"- GPU {g['index']} {bdf} mig={g.get('mig')} mode={g.get('mode')} driver={driver_of(bdf)}")
        if g.get("mig"):
            try:
                for p in list_profiles(int(g["index"])):
                    print(f"    {p['name']} id={p['id']} free={p['free']}/{p['total']}")
            except Exception as exc:
                print(f"    (nvidia-smi unavailable: {exc})")
            for vf in virtfn_bdfs(bdf):
                print(f"    VF {vf} driver={driver_of(vf)}")
    print("\n## VMs")
    for vm in cfg.get("vms", []):
        print(f"- {vm['name']} gpu_type={vm.get('gpu_type')} profile={vm.get('mig_profile','-')} "
              f"mac={vm_mac(vm['name'], vm.get('mac',''))} src={vm.get('vf_bdf') or 'PF'}")


def cmd_net_check(args):
    cfg = load(args)
    for line in net_check_lines(cfg):
        print(line)
    print("\nManual proof on uplink (run where libvirt is installed):")
    print("  sudo tcpdump -i <uplink> -e -nn 'ether src <host-mac>'   # only host MAC leaves host")
    print("  bridge fdb show br virbr0                               # guest MACs stay here")
    print("  ip neigh show dev <uplink>                              # only host MAC upstream")


def main(argv=None):
    p = argparse.ArgumentParser(prog="gide", description="GPU Infrastructure Deployment Engine")
    p.add_argument("--config", default=os.environ.get("GIDE_CONFIG", "config.yaml"))
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("plan").set_defaults(fn=cmd_plan)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    sub.add_parser("status").set_defaults(fn=cmd_status)

    m = sub.add_parser("mig")
    ms = m.add_subparsers(dest="mig_cmd", required=True)
    a = ms.add_parser("apply")
    a.add_argument("--gpu", type=int, default=None)
    a.add_argument("--yes", action="store_true", help="actually execute (default: dry-run)")
    a.set_defaults(fn=cmd_mig_apply)

    b = sub.add_parser("bind")
    b.add_argument("--gpu", type=int, required=True)
    b.add_argument("--yes", action="store_true", help="actually bind (default: dry-run)")
    b.set_defaults(fn=cmd_bind)

    v = sub.add_parser("vm")
    vs = v.add_subparsers(dest="vm_cmd", required=True)
    d = vs.add_parser("define")
    d.add_argument("name", nargs="?", default=None)
    d.add_argument("--all", action="store_true")
    d.add_argument("--yes", action="store_true", help="actually run virsh (default: dry-run)")
    d.set_defaults(fn=cmd_vm_define)
    s = vs.add_parser("start")
    s.add_argument("name", nargs="?", default=None)
    s.add_argument("--all", action="store_true")
    s.add_argument("--yes", action="store_true", help="actually run virsh (default: dry-run)")
    s.set_defaults(fn=cmd_vm_start)

    n = sub.add_parser("net")
    ns = n.add_subparsers(dest="net_cmd", required=True)
    ns.add_parser("check").set_defaults(fn=cmd_net_check)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
