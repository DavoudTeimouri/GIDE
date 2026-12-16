## 11. GPU Preparation: MIG on/off per Physical GPU

No workload may own a target GPU during this step (stop GPU workloads
before toggling MIG).

### 11a. Mig-off GPUs → Whole-gpu VFIO

Repeat per GPU planned MIG off:

```bash
nvidia-smi mig -lgi -i <gpu-index>          # instances? stop VMs using them first
virsh destroy <vm-using-this-gpu>            # if any
sudo nvidia-smi mig -i <gpu-index> -dgi      # destroy instances (no-op if none)
sudo nvidia-smi -i <gpu-index> -mig 0
nvidia-smi -q -i <gpu-index> | grep -A2 "MIG Mode"   # expect Disabled
```

Bind the PF to `vfio-pci` manually:

```bash
BDF=<physical-bdf>
DEV=/sys/bus/pci/devices/$BDF
echo vfio-pci | sudo tee "$DEV/driver_override"
echo 1 | sudo tee "$DEV/remove"
echo 1 | sudo tee "$DEV/rescan"
echo "$BDF" | sudo tee /sys/bus/pci/drivers/vfio-pci/bind
lspci -D -s "$BDF" -k   # expect: Kernel driver in use: vfio-pci
```

Record BDF as the future PF source. **Customize:** nothing here — PF is
the whole card. Rebind to host later with
`echo nvidia > $DEV/driver_override` + remove/rescan (Step 15).

### 11b. Mig-on GPUs → Instances + Vfs

```bash
sudo nvidia-smi -i <gpu-index> -mig 1
nvidia-smi -q -i <gpu-index> | grep -A2 "MIG Mode"   # expect Enabled
nvidia-smi mig -lgip -i <gpu-index>    # profile IDs (host-authoritative)
nvidia-smi mig -lgipp -i <gpu-index>   # valid placements
```

Create the planned layout (repeat ID per instance; `-C` required):

```bash
sudo nvidia-smi mig -i <gpu-index> -cgi <profile-id>,<profile-id>,... -C
nvidia-smi -L
nvidia-smi mig -lgi -i <gpu-index>
```

A MIG instance is **not** a PCI device. Its guest-visible form is the
SR-IOV VF created by the host driver:

```bash
PF=<physical-bdf>
for f in /sys/bus/pci/devices/$PF/virtfn*; do
  printf '%s -> %s\n' "$f" "$(basename "$(readlink -f "$f")")"
done
```

Record per instance: GPU index | profile | GI/CI | **VF BDF** | VM.
If the VF has `nvidia/current_vgpu_type`, write the vGPU type matching
the profile (per NVIDIA vGPU docs for your driver branch) before binding.

Bind each assigned VF (same pattern as PF above):

```bash
VF_BDF=<vf-bdf>
DEV=/sys/bus/pci/devices/$VF_BDF
echo vfio-pci | sudo tee "$DEV/driver_override"
echo 1 | sudo tee "$DEV/remove"
echo 1 | sudo tee "$DEV/rescan"
echo "$VF_BDF" | sudo tee /sys/bus/pci/drivers/vfio-pci/bind
lspci -D -s "$VF_BDF" -k
```

**Customize:** which GPUs are MIG on/off, profile mix/count per GPU
(only placements `-lgipp` lists), which VF goes to which VM, vGPU type
value. Profile IDs always from this host's `-lgip` output.

Confirm: `nvidia-smi -L` shows planned MIG devices; every instance has
one VF; every VF bound to `vfio-pci`; PF still on host `nvidia` driver.

Destroy layout (return to whole GPU): stop VMs →
`nvidia-smi mig -i <gpu> -dgi` → `nvidia-smi -i <gpu> -mig 0`.

---
