# KVM manual setup guide

Manual procedure for an Ubuntu KVM host with supported NVIDIA GPUs.
No Ansible playbooks or automation scripts are used in this phase.
Follow the steps in order, confirm each expected result, then record
the values in Step 0. Automation can be added after these steps are
confirmed on the target host.

Examples in this guide use placeholders such as `<gpu-index>`,
`<bdf>`, and `<profile-id>`. Replace every placeholder with values
from the target host.

## Step 0 — Record the plan

Fill this table before changing the host:

| GPU index | Physical BDF | MIG on/off | MIG layout to create | VM name | Guest GPU source |
|---|---|---|---|---|---|
| 0 | `<bdf>` | on | `<profiles and counts>` | `<vm>` | VF BDF from Step 8 |
| 1 | `<bdf>` | on/off | `<none or profiles>` | `<vm>` | PF or VF BDF |
| 2 | `<bdf>` | on/off | `<none or profiles>` | `<vm>` | PF or VF BDF |
| 3 | `<bdf>` | on/off | `<none or profiles>` | `<vm>` | PF or VF BDF |
| 4 | `<bdf>` | off | none | `<vm>` | PF BDF |
| 5 | `<bdf>` | off | none | `<vm>` | PF BDF |
| 6 | `<bdf>` | off | none | `<vm>` | PF BDF |
| 7 | `<bdf>` | off | none | `<vm>` | PF BDF |

Rules for the plan:

- MIG is enabled or disabled **per physical GPU**, not globally.
- One MIG instance goes to one VM.
- A whole physical GPU goes to one VM.
- Record at least two GPUs in each group when that is the intended design:
  some GPUs with MIG on, some with MIG off.
- VM networking is always NAT. Do not plan bridged NICs where guest MAC
  hiding is required.

Confirm:

- [ ] Every GPU index and physical BDF is recorded.
- [ ] MIG on/off decision is recorded for every GPU.
- [ ] VM name and intended GPU source are recorded for every VM.

## Step 1 — Prepare Ubuntu and KVM packages

Run on the host:

```bash
sudo apt update
sudo apt install -y qemu-kvm libvirt-daemon-system libvirt-clients \
  bridge-utils virtinst ovmf cpu-checker pciutils kmod libxml2-utils \
  linux-tools-common linux-tools-generic dmidecode

sudo usermod -aG libvirt,kvm "$USER"
sudo systemctl enable --now libvirtd.service libvirtd.socket
kvm-ok
virsh version
```

Log out and back in, or reboot, so the new group membership applies.

Expected:

- `kvm-ok` reports hardware virtualization support.
- `virsh version` prints a libvirt version without errors.

## Step 2 — Enable IOMMU in BIOS and kernel

In BIOS/UEFI, enable the IOMMU feature for the CPU vendor
(VT-d for Intel, AMD-Vi for AMD). Enable SR-IOV if the platform exposes it.

Back up and edit the kernel parameters manually:

```bash
sudo cp /etc/default/grub /etc/default/grub.bak
sudoedit /etc/default/grub
```

Set one of these values in `GRUB_CMDLINE_LINUX_DEFAULT`:

```text
Intel: quiet splash intel_iommu=on iommu=pt
AMD:   quiet splash amd_iommu=on iommu=pt
```

Apply and reboot:

```bash
sudo update-grub
sudo reboot
```

After reboot, verify:

```bash
cat /proc/cmdline
dmesg | grep -i iommu
ls /sys/kernel/iommu_groups | wc -l
```

Expected:

- The selected `iommu=on iommu=pt` parameters appear in `/proc/cmdline`.
- The IOMMU group count is greater than zero.

Stop here if the count is zero. GPU passthrough will not work until
IOMMU is active.

## Step 3 — Load VFIO modules

Create the module list manually:

```bash
sudo tee /etc/modules-load.d/vfio.conf >/dev/null <<'EOF'
vfio
vfio_iommu_type1
vfio_pci
EOF

sudo modprobe vfio
sudo modprobe vfio_iommu_type1
sudo modprobe vfio_pci
lsmod | grep vfio
```

Do not globally blacklist the NVIDIA driver. MIG-enabled GPUs keep the
host NVIDIA driver loaded because that driver owns MIG instances and VFs.
Devices are bound to `vfio-pci` one by one in later steps.

## Step 4 — Install and verify the NVIDIA host driver

Install the supported NVIDIA driver branch for the installed GPU and
Ubuntu release. With Ubuntu driver selection, the manual install is:

```bash
sudo ubuntu-drivers autoinstall
sudo reboot
```

After reboot, verify:

```bash
nvidia-smi
nvidia-smi -L
nvidia-smi --query-gpu=index,pci.bus_id,name --format=csv
```

Record the mapping from GPU index to physical BDF. Also record:

```bash
lspci -Dnn | grep -i nvidia
```

Expected:

- All planned GPUs are listed.
- The driver version is the same branch that will be matched inside
  MIG/vGPU guests where that guest driver type is used.
- Secure Boot, if enabled, does not prevent the NVIDIA kernel module
  from loading. Resolve any module-signing problem before continuing.

## Step 5 — Confirm no workload owns a GPU before MIG changes

MIG enable, MIG disable, instance creation, and VFIO binding can fail
while a process uses the GPU.

```bash
nvidia-smi
sudo fuser -v /dev/nvidia* 2>/dev/null || true
```

Stop host containers, GPU workloads, and monitoring processes that hold
the target GPU. Do not kill processes blindly; stop the owning service
or workload normally.

## Step 6 — GPUs with MIG off: bind the whole GPU to VFIO

Repeat this step for every GPU planned as MIG off.

First confirm whether MIG instances exist:

```bash
nvidia-smi mig -lgi -i <gpu-index>
```

If instances are listed, stop every VM using them, then destroy them:

```bash
virsh destroy <vm-using-this-gpu>
sudo nvidia-smi mig -i <gpu-index> -dgi
sudo nvidia-smi -i <gpu-index> -mig 0
nvidia-smi -q -i <gpu-index> | grep -A2 "MIG Mode"
```

Expected: MIG Mode Current is `Disabled`.

Now bind the physical function (PF) to `vfio-pci` manually:

```bash
BDF=<physical-bdf>   # example form: 0000:18:00.0
DEV=/sys/bus/pci/devices/$BDF

echo vfio-pci | sudo tee "$DEV/driver_override"
echo 1 | sudo tee "$DEV/remove"
echo 1 | sudo tee "$DEV/rescan"
echo "$BDF" | sudo tee /sys/bus/pci/drivers/vfio-pci/bind
lspci -D -s "$BDF" -k
```

Expected: `Kernel driver in use: vfio-pci`.

Record this PF BDF as the guest GPU source for its one VM.

## Step 7 — GPUs with MIG on: enable MIG

Repeat this step for every GPU planned as MIG on.

```bash
sudo nvidia-smi -i <gpu-index> -mig 1
nvidia-smi -q -i <gpu-index> | grep -A2 "MIG Mode"
```

Expected: MIG Mode Current is `Enabled`.

If the command reports the GPU is in use, return to Step 5 and stop the
owning workload before retrying.

## Step 8 — Create MIG instances and record each VF

List the profiles and valid placements on the target GPU:

```bash
nvidia-smi mig -lgip -i <gpu-index>
nvidia-smi mig -lgipp -i <gpu-index>
```

Record the profile ID for every profile in the planned layout. Profile
IDs come from the host output; do not copy IDs from another GPU, driver,
or machine.

Create the planned layout. Repeat each profile ID once per instance:

```bash
sudo nvidia-smi mig -i <gpu-index> -cgi <profile-id>,<profile-id>,... -C
```

The `-C` option is required so compute instances are created with the
GPU instances.

Verify:

```bash
nvidia-smi -L
nvidia-smi mig -lgi -i <gpu-index>
```

Discover the SR-IOV virtual functions created for the MIG instances:

```bash
PF=<physical-bdf>
for f in /sys/bus/pci/devices/$PF/virtfn*; do
  printf '%s -> %s\n' "$f" "$(basename "$(readlink -f "$f")")"
done
```

Record one row per instance:

```text
GPU index | MIG profile | GI/CI from nvidia-smi output | VF BDF | VM name
```

If a VF exposes an `nvidia/current_vgpu_type` sysfs entry, set the vGPU
type that matches the MIG profile before binding it, following the
NVIDIA vGPU documentation for the installed driver branch.

Expected:

- `nvidia-smi -L` shows the planned MIG devices.
- Every planned instance has exactly one recorded VF BDF.
- Every VF BDF is assigned to exactly one VM.

## Step 9 — Bind each MIG VF to VFIO

Repeat for every VF assigned to a VM:

```bash
VF_BDF=<vf-bdf>
DEV=/sys/bus/pci/devices/$VF_BDF

echo vfio-pci | sudo tee "$DEV/driver_override"
echo 1 | sudo tee "$DEV/remove"
echo 1 | sudo tee "$DEV/rescan"
echo "$VF_BDF" | sudo tee /sys/bus/pci/drivers/vfio-pci/bind
lspci -D -s "$VF_BDF" -k
```

Expected: `Kernel driver in use: vfio-pci`.

Binding a VF does not unload the host NVIDIA driver. The physical GPU
stays managed by the host driver, which owns MIG state.

## Step 10 — Start the NAT network

This step is required for hiding guest MAC addresses from the physical
network.

```bash
virsh net-info default
virsh net-start default
virsh net-autostart default
virsh net-dumpxml default
ip link show virbr0
```

Expected:

- `Active: yes`
- `Autostart: yes`
- Bridge `virbr0` exists.

NAT behavior:

1. The guest NIC is attached to libvirt network `default`.
2. Guest frames reach `virbr0` with the guest MAC as source.
3. Host NAT rewrites the source IP and source MAC to the host values.
4. The physical network sees only the host IP and host MAC.

Do not use a bridged or hostdev NIC for these VMs. A bridged guest MAC
appears on the physical LAN.

## Step 11 — Create disks and install guest operating systems

Install each guest first without GPU passthrough. Create a blank disk
inside the host image directory:

```bash
sudo qemu-img create -f qcow2 /var/lib/libvirt/images/<vm-name>.qcow2 <size>G
```

Then install the guest operating system with `virt-install`, an existing
prepared image, or another approved manual installation method. The
important requirement for this guide is:

```text
Network: default (NAT)
GPU passthrough: none during initial OS installation
```

Record the guest name, disk path, vCPU count, memory, and generated
guest MAC:

```bash
virsh dominfo <vm-name>
virsh domiflist <vm-name>
```

Shut the guest down after installation:

```bash
virsh shutdown <vm-name>
virsh list --all
```

## Step 12 — Attach the GPU to its VM manually

Examples of complete resulting domains are in:

- `hypervisors/kvm/examples/vm-mig-small.xml` — MIG VF guest
- `hypervisors/kvm/examples/vm-full-gpu.xml` — whole-GPU guest

For an already installed VM, attach only the `<hostdev>` manually.
Create the snippet inside this repository checkout, for example at
`.gide-tmp/<vm-name>-gpu.xml`:

```xml
<hostdev mode="subsystem" type="pci" managed="no">
  <driver name="vfio"/>
  <source>
    <address domain="0x<domain>" bus="0x<bus>" slot="0x<slot>" function="0x<function>"/>
  </source>
  <rom bar="off"/>
</hostdev>
```

Split the recorded source BDF into domain, bus, slot, and function.
Use the VF BDF for a MIG VM and the PF BDF for a whole-GPU VM.

Validate and attach while the VM is shut off:

```bash
xmllint --noout .gide-tmp/<vm-name>-gpu.xml
virsh attach-device <vm-name> .gide-tmp/<vm-name>-gpu.xml --persistent
rm -rf .gide-tmp/<vm-name>-gpu.xml
```

Keep `managed="no"`. Libvirt managed mode would try to swap the whole
physical GPU driver and would fight the host driver that owns MIG state.

Start and enable autostart:

```bash
virsh start <vm-name>
virsh autostart <vm-name>
virsh dumpxml <vm-name> | grep -A8 "<hostdev"
```

Expected:

- The XML contains `managed="no"` and driver `vfio`.
- The source address matches the recorded PF or VF BDF.

## Step 13 — Install the correct driver inside each guest

For a whole-GPU VFIO guest, install the standard proprietary NVIDIA
data-center driver supported for the guest operating system.

For a MIG VF guest, install the NVIDIA AI Enterprise vGPU guest driver
matching the host driver branch, including its license client. This
guest type requires the applicable NVIDIA AI Enterprise licensing.
The open kernel NVIDIA module is not the vGPU guest driver.

Verify inside the guest:

```bash
nvidia-smi
nvidia-smi -L
lspci | grep -i nvidia
```

Expected:

- A whole-GPU guest sees the full supported GPU.
- A MIG guest sees only its assigned MIG instance/profile.
- The guest driver version matches the plan for its GPU type.

License-free alternative for MIG partitioning: pass one whole GPU to
one VFIO guest, then create and assign MIG instances inside that guest
for containers or workloads. This does not give each MIG instance its
own VM.

## Step 14 — Verify NAT hides guest MAC addresses

On the host, confirm the running NAT state:

```bash
virsh net-info default
virsh domiflist <vm-name>
bridge fdb show br virbr0
sudo iptables -t nat -L POSTROUTING -n
ip neigh show dev <host-uplink>
```

With traffic running from the guest, inspect the uplink:

```bash
sudo tcpdump -i <host-uplink> -e -nn
```

Expected:

- Guest MACs are visible on `virbr0`.
- Uplink frames use the host MAC as source.
- Upstream neighbors show the host MAC, not guest MACs.

Limits to confirm and accept:

- The host administrator can still see guest MACs on `virbr0`.
- Protocols that embed MAC or IP addresses inside payloads can still
  leak that data inside the payload.
- NAT blocks unsolicited inbound connections. Use host SSH forwarding,
  an explicit libvirt port forward, or a host proxy where inbound
  access is required.

## Step 15 — Confirmation checklist

Save command output used for confirmation inside this repository, for
example under `.gide-tmp/confirm/`, while the manual setup is reviewed.
Remove that directory before committing.

- [ ] BIOS IOMMU is enabled and `/sys/kernel/iommu_groups` is non-empty.
- [ ] `vfio`, `vfio_iommu_type1`, and `vfio_pci` modules load.
- [ ] Host `nvidia-smi` lists every planned GPU.
- [ ] Every MIG-off GPU reports MIG `Disabled` and driver `vfio-pci`.
- [ ] Every MIG-on GPU reports MIG `Enabled`.
- [ ] Every planned MIG instance was created with `-C`.
- [ ] Every MIG instance maps to one recorded VF assigned to one VM.
- [ ] Every assigned VF reports driver `vfio-pci`.
- [ ] Network `default` is active with autostart and uses NAT.
- [ ] Every VM NIC uses network `default`, not a bridge or hostdev NIC.
- [ ] Every VM starts and its domain XML has `hostdev managed="no"`.
- [ ] `nvidia-smi` inside each guest shows the intended GPU or MIG instance.
- [ ] Uplink capture shows the host MAC, while guest MACs remain on `virbr0`.

Do not automate a step until its manual command and expected output
above are confirmed.

## Step 16 — Reboot behavior

MIG layout is not persistent across reboot. After every host reboot,
repeat the required parts manually in this order:

1. Verify IOMMU and loaded VFIO modules.
2. Verify the host NVIDIA driver and GPU inventory.
3. For MIG-on GPUs, enable MIG and recreate the planned instances.
4. Discover and record the VF BDFs again.
5. Bind assigned VFs and whole-GPU PFs to `vfio-pci`.
6. Start the NAT network if it is not active.
7. Only then start VMs or rely on VM autostart.

If a VM autostarts before its VF is bound, shut it down, bind the VF,
and start it again.

## Step 17 — Undo and return a GPU

For a MIG GPU:

```bash
virsh destroy <vm>
sudo nvidia-smi mig -i <gpu-index> -dgi
sudo nvidia-smi -i <gpu-index> -mig 0
```

For a whole-GPU VFIO VM:

```bash
virsh destroy <vm>
echo nvidia | sudo tee /sys/bus/pci/devices/<pf-bdf>/driver_override
echo 1 | sudo tee /sys/bus/pci/devices/<pf-bdf>/remove
echo 1 | sudo tee /sys/bus/pci/devices/<pf-bdf>/rescan
sudo systemctl start nvidia-persistenced
nvidia-smi
```

## Troubleshooting

| Symptom | Manual check |
|---|---|
| No IOMMU groups | BIOS IOMMU setting, kernel parameters, reboot |
| MIG toggle says GPU in use | Step 5; stop the workload normally |
| Profile placement rejected | Re-run `-lgip` and `-lgipp`; choose a listed placement |
| Instance created but no compute instance | Recreate with `-C` after removing the incomplete layout |
| No VF under `virtfn*` | Confirm MIG is enabled, instances exist, and read back `nvidia-smi -L` |
| VM starts without GPU | Confirm source BDF, VF/PF binding, and `managed="no"` |
| Guest sees no NVIDIA device | Confirm domain XML after `virsh dumpxml`, then guest PCI enumeration |
| Guest driver fails | Match driver type and branch to VFIO-full or MIG vGPU guest |
| Guest MAC appears upstream | Confirm NIC type is `network=default`; remove any bridge/hostdev NIC |
| Works until reboot | Repeat Step 16 in order |

## Examples

- `hypervisors/kvm/examples/vm-mig-small.xml`
- `hypervisors/kvm/examples/vm-full-gpu.xml`

Replace every placeholder and example value before use. MIG profile
names and IDs must come from the target host output in Step 8.
