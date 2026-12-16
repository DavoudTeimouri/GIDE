# MIG preparation (per physical GPU) — shared reference

Canonical MIG on/off and instance creation for all guides. MIG is
**per physical GPU**, never global. One owner per GPU: manual
`nvidia-smi` XOR operator MIG manager — never both.

## MIG-off → whole GPU

```bash
nvidia-smi mig -lgi -i <gpu-index>          # instances? stop owners first
sudo nvidia-smi mig -i <gpu-index> -dgi      # destroy instances (no-op if none)
sudo nvidia-smi -i <gpu-index> -mig 0
nvidia-smi -q -i <gpu-index> | grep -A2 "MIG Mode"   # expect Disabled
```

## MIG-on → instances

```bash
sudo nvidia-smi -i <gpu-index> -mig 1
nvidia-smi -q -i <gpu-index> | grep -A2 "MIG Mode"   # expect Enabled
nvidia-smi mig -lgip -i <gpu-index>    # profile IDs (host-authoritative)
nvidia-smi mig -lgipp -i <gpu-index>   # valid placements
sudo nvidia-smi mig -i <gpu-index> -cgi <profile-id>,<profile-id>,... -C
nvidia-smi -L
nvidia-smi mig -lgi -i <gpu-index>
```

`-C` is required (creates compute instances with GPU instances).
Profile IDs and placements come from **this host's** output — never
copy from another GPU/driver/machine.

## VF discovery (KVM only — MIG VF guests)

A MIG instance is **not** a PCI device. Its guest-visible form is the
SR-IOV VF created by the host driver:

```bash
PF=<physical-bdf>
for f in /sys/bus/pci/devices/$PF/virtfn*; do
  printf '%s -> %s\n' "$f" "$(basename "$(readlink -f "$f")")"
done
```

Record per instance: GPU index | profile | GI/CI | VF BDF | VM name.
If the VF exposes `nvidia/current_vgpu_type`, write the vGPU type
matching the profile before binding (per NVIDIA vGPU docs for your
driver branch).

Bind each assigned VF to `vfio-pci`:

```bash
VF_BDF=<vf-bdf>
DEV=/sys/bus/pci/devices/$VF_BDF
echo vfio-pci | sudo tee "$DEV/driver_override"
echo 1 | sudo tee "$DEV/remove"
echo 1 | sudo tee "$DEV/rescan"
echo "$VF_BDF" | sudo tee /sys/bus/pci/drivers/vfio-pci/bind
lspci -D -s "$VF_BDF" -k
```

PF stays on host `nvidia` driver (owns MIG state). `managed="no"` in
VM domain XML — libvirt managed mode would fight the host driver.

## Destroy layout

Stop owners (VMs/pods) →
`nvidia-smi mig -i <gpu> -dgi` → `nvidia-smi -i <gpu> -mig 0`.

## Reboot behavior

MIG does not persist across reboot. After reboot, recreate in order:
driver verify → MIG enable → instances → (KVM: rediscover VFs + bind)
→ start workloads. If operator MIG manager owns layouts, it recreates
on node start — do not also run manual commands on those GPUs.

## Customize

On/off split per GPU, profile mix/count (only `-lgipp` placements),
which VF goes to which VM (KVM), MIG strategy single/mixed
(orchestrators). Record all in Step-0 plan.
