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
