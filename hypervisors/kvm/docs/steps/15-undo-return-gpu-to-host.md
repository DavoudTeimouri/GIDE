## 15. Undo / Return GPU to Host

MIG GPU: `virsh destroy <vm>` →
`nvidia-smi mig -i <gpu> -dgi` → `nvidia-smi -i <gpu> -mig 0`.

Whole-GPU VFIO: `virsh destroy <vm>`, then:

```bash
echo nvidia | sudo tee /sys/bus/pci/devices/<pf-bdf>/driver_override
echo 1 | sudo tee /sys/bus/pci/devices/<pf-bdf>/remove
echo 1 | sudo tee /sys/bus/pci/devices/<pf-bdf>/rescan
sudo systemctl start nvidia-persistenced
nvidia-smi
```
