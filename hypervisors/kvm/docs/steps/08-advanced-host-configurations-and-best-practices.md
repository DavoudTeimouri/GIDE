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
