# MIG instances as KVM vGPU VMs (supported GPU)

## 1. What MIG is, in one paragraph

MIG is a **host-driver** feature. `nvidia-smi -i <gpu> -mig 1` flips one
physical GPU into MIG mode; `nvidia-smi mig -cgi <profile-ids> -C -i <gpu>`
then creates GPU Instances (GIs) + Compute Instances (CIs). A GI/CI pair is
**not a PCI device** — you cannot hand one to libvirt directly. What you can
hand to a VM is the **SR-IOV Virtual Function** that the host driver creates
for the MIG instance. That VF is a real PCI function, VFIO-bindable, and
looks inside the guest like a small GPU. NVIDIA calls this mode **vGPU with
MIG-backed profiles**, and it needs the NVIDIA AI Enterprise guest driver.

## 2. Host sequence (per MIG GPU)

```bash
GPU=0
sudo nvidia-smi -i $GPU -mig 1
nvidia-smi mig -lgip -i $GPU                 # -> profile IDs (authoritative)
sudo nvidia-smi mig -cgi <id,id,...> -C -i $GPU
nvidia-smi -L                                # MIG devices + UUIDs
ls -l  /sys/bus/pci/devices/0000:18:00.0/virtfn*   # PF -> VF BDFs
```

supported GPU (supported memory) profiles: `1g.18gb` (x7), `1g.18gb+me`, `1g.35gb` (x4),
`2g.35gb` (x3), `3g.71gb` (x2), `4g.71gb` (x1), `<full-profile>` (x1). Only
hardware-valid placements are accepted; e.g. `4g.71gb + 3g.71gb`,
`4g.71gb + 2g.35gb + 1g.18gb`, or `<full-profile>`.

GIDE drives this per GPU from `config.yaml` (`mig: true`):
`scripts/kvm.sh mig enable 0 --yes`. Enable is skipped when
`nvidia-smi -q` already reports `MIG Mode: Enabled` (Hopper toggles MIG on
demand, no reboot/reset needed).

Destroy (all instances on GPU first, then disable):

```bash
sudo nvidia-smi mig -dgi -i 0
sudo nvidia-smi -i 0 -mig 0
```

GIDE refuses nothing here by itself — stop the VMs using those VFs first
(`virsh destroy <vm>`); the PF cannot leave MIG mode while VFIO holds a VF.

## 3. VF -> VM

```bash
# host: bind the VF (not the PF) to vfio-pci
hypervisors/kvm/scripts/vfio.sh bind 0000:18:00.1 --yes          # binds VF BDFs from config/sysfs
ansible-playbook hypervisors/kvm/ansible/deploy.yml # domain XML with <hostdev> = VF
```

Domain snippet (`examples/vm-mig-small.xml` is the full rendered file):

```xml
<hostdev mode="subsystem" type="pci" managed="no">
  <driver name="vfio"/>
  <source><address domain="0x0000" bus="0x18" slot="0x00" function="0x1"/></source>
  <rom bar="off"/>
</hostdev>
```

`managed="no"` is mandatory: libvirt managed mode would try to swap the
**whole PF** between `nvidia` and `vfio-pci`, breaking the host driver that
owns MIG state. GIDE owns every bind.

Guest side: install the **NVIDIA AI Enterprise (vGPU) guest driver** matching
the host driver branch, plus `nvidia-gridd` license client. The standard
open-kernel `nvidia` DKMS module does **not** drive vGPU/MIG VFs. Verify in
guest: `nvidia-smi` shows the small profile (e.g. `NVIDIA supported GPU MIG 1g.18gb`).

## 4. Alternative without vGPU license: MIG inside a VFIO guest

Pass the **whole PF** to one VM (MIG off on host, `docs/full-vfio-vm.md`),
then inside that VM run `nvidia-smi -mig 1` + `-cgi` and give each MIG
instance to a container/pod in the guest. Host driver license: none needed.
Trade-off: one VM owns the entire GPU — no VM-level slicing/host isolation.

## 5. Cleanup order (important)

1. `virsh destroy <vm>` for every VM using a VF of this GPU.
2. Undefine VM or leave defined — vfio-pci stays bound to the VF, host PF
   still owns MIG. To destroy instances, VMs holding VFs must be shut down.
3. `nvidia-smi mig -dgi -i <gpu>`, then `-mig 0` if returning to full-GPU.
4. Rebind PF to `nvidia` if host compute/DCGM needs it again.
