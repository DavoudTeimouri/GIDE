# Whole-GPU VFIO VMs (MIG-disabled GPUs)

For GPUs with `mig: false` in `config.yaml`: destroy any MIG instances,
disable MIG, then hand the entire physical GPU to **one** VM.

## 1. Host sequence

```bash
GPU=4
sudo nvidia-smi mig -dgi -i $GPU   # no-op if MIG already off
sudo nvidia-smi -i $GPU -mig 0
# stop every process using the GPU (containers, DCGM exporter, persistenced)
sudo systemctl stop nvidia-persistenced
sudo fuser -v /dev/nvidia*         # must be empty
hypervisors/kvm/scripts/vfio.sh bind 0000:a9:00.0 --yes # driver_override + remove/rescan + vfio-pci bind
lspci -D -s 0000:a9:00.0 -k        # Kernel driver in use: vfio-pci
ansible-playbook hypervisors/kvm/ansible/deploy.yml
```

GIDE never unloads the `nvidia` module and never kills processes — a failed
unbind means something still holds the GPU; `scripts/kvm.sh check` prints the
current driver per GPU so you can see it.

## 2. Domain XML

Full file: `examples/vm-full-gpu.xml`. Source address is the **PF BDF**.
supported GPU data-center cards have no companion audio function, so no
`multifunction` handling is needed (unlike consumer RTX cards).

```xml
<hostdev mode="subsystem" type="pci" managed="no">
  <driver name="vfio"/>
  <source><address domain="0x0000" bus="0xa9" slot="0x00" function="0x0"/></source>
  <rom bar="off"/>
</hostdev>
```

Guest driver: standard proprietary NVIDIA data-center driver (DKMS
`nvidia-driver-<branch>`, **not** `-open` if you also run vGPU guests on
this host — keep one consistent host branch). NVLink/NVSwitch only works
inside a single VM when all fabric GPUs are passed to that same VM;
GIDE's model is **one GPU per VM**, so treat each VM as an isolated island.

## 3. Return GPU to host

```bash
virsh destroy vm-vfio-00
# rebind PF to nvidia:
echo nvidia > /sys/bus/pci/devices/0000:a9:00.0/driver_override
echo 1 > /sys/bus/pci/devices/0000:a9:00.0/remove
echo 1 > /sys/bus/pci/devices/0000:a9:00.0/rescan
sudo systemctl start nvidia-persistenced
nvidia-smi   # warm-up query; containers need one CUDA init after rebind
```
