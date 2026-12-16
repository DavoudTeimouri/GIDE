## 10. Template (golden image) preparation

Build one clean VM, install OS + base tools, generalize, clone from it.

1. Create/install a base VM with **no GPU passthrough**, NAT network
   (Step 9) so updates work through host NAT. Install OS, security updates, SSH key,
   `cloud-init` if your guests use it, guest agents (`qemu-guest-agent`).
   Install **no NVIDIA guest driver** in the base template (Step 4.1):
   clones get Job B/C per VM in Step 12. Only a dedicated
   `gpu-template` (whole-GPU clones only) may bake Job B.
2. Customize the guest: hostname placeholder, remove SSH host keys
   and machine-id if cloning many guests (`rm /etc/ssh/ssh_host_*`,
   `truncate -s 0 /etc/machine-id`, cloud-init `datasource` cleanup),
   clear shell history/logs.
3. Shut down and snapshot/export the base disk:

```bash
virsh shutdown <tpl-vm>
virsh dumpxml <tpl-vm> > <tpl-vm>.xml
qemu-img convert -f qcow2 -O qcow2 /var/lib/libvirt/images/<tpl-vm>.qcow2 \
  /var/lib/libvirt/images/<tpl-name>.qcow2
```

Store the template disk read-only in its pool (chmod/`chattr` per your
policy), keep `<tpl-vm>.xml` with it.

4. Clone per workload with a backing file (fast, thin) or full copy:

```bash
qemu-img create -f qcow2 -b /var/lib/libvirt/images/<tpl-name>.qcow2 \
  -F qcow2 /var/lib/libvirt/images/<vm-name>.qcow2 <size>G
# full copy instead: qemu-img convert -O qcow2 <tpl> <vm-disk>
```

**Customize:** template name/version suffix (`tpl-ubuntu2404-v1`),
disk size on clone (grow only; shrink needs guest shrink first),
cloud-init user-data/meta-data per clone (`--cloud-init` with
virt-install, or `#cloud-config` in guest), hostname/user per clone.

Confirm: two clones boot with distinct host keys/machine-ids, distinct
hostnames, working NAT updates.

---
