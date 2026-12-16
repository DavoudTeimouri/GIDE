## 5. Storage Preparation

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
