# KVM setup guide

Text-only manual guide, split into per-step files. No scripts, no
Ansible automation yet — automation follows after manual steps are
confirmed on a host (see `docs/automation-plan.md`).

> **Network rule (non-negotiable):** VMs are never exposed to any
> physical network. Every VM NIC attaches to a host-local NAT
> network (`virbr0` or custom virbr). All VM traffic goes through
> the host. No bridged NICs, no SR-IOV NIC passthrough, no VM IP
> routed on the LAN. See Step 6 (host routing/gateway) and Step 9
> (NAT-only networks).

Supported GPU = any NVIDIA GPU that supports MIG and PCIe passthrough
on your driver branch. GPU model is never assumed.

**Customize every step:** each step lists defaults, then a Customize
note. Replace every `<placeholder>` with host values. Never copy MIG
profile IDs, BDFs, MACs, or paths from another machine.

## Topology

```text
upstream LAN / internet
        |
   <gateway>  (upstream router)
        |
   eno1  <host-ip>   <- host management + NAT egress (ONLY physical NIC path)
   host OS: routing, NAT MASQUERADE, firewall FORWARD policy, DNS
        |
   virbr0 192.168.122.1  <- guest gateway (host end of NAT bridge)
        |
   tap0/tap1 ...  VM NICs (guest MACs exist only east of virbr0)
```

## Steps

- [Step 00: Record Your Plan First](steps/00-record-your-plan-first.md)
- [Step 01: Operating System Preparation](steps/01-operating-system-preparation.md)
- [Step 02: BIOS/Firmware Preparation](steps/02-biosfirmware-preparation.md)
- [Step 03: Kernel: IOMMU + VFIO](steps/03-kernel-iommu-vfio.md)
- [Step 04: Required Tools and Software](steps/04-required-tools-and-software.md)
- [Step 05: Storage Preparation](steps/05-storage-preparation.md)
- [Step 06: Host Network, Routing, and Gateway Configuration](steps/06-host-network-routing-and-gateway-configuration.md)
- [Step 07: Management Tools (Local and Remote)](steps/07-management-tools-local-and-remote.md)
- [Step 08: Advanced Host Configurations and Best Practices](steps/08-advanced-host-configurations-and-best-practices.md)
- [Step 09: VM Networks: NAT Only, Everything Through the Host](steps/09-vm-networks-nat-only-everything-through-the-host.md)
- [Step 10: Template (Golden Image) Preparation](steps/10-template-golden-image-preparation.md)
- [Step 11: GPU Preparation: MIG on/off per Physical GPU](steps/11-gpu-preparation-mig-onoff-per-physical-gpu.md)
- [Step 12: Virtual Machines and GPU Assignment](steps/12-virtual-machines-and-gpu-assignment.md)
- [Step 13: Changing VMs after Creation](steps/13-changing-vms-after-creation.md)
- [Step 14: Reboot Behavior](steps/14-reboot-behavior.md)
- [Step 15: Undo / Return GPU to Host](steps/15-undo-return-gpu-to-host.md)
- [Step 16: Confirmation Checklist](steps/16-confirmation-checklist.md)
- [Step 17: Troubleshooting](steps/17-troubleshooting.md)

## References

- [Shared: NVIDIA driver](../../shared/nvidia-driver.md)
- [Shared: MIG](../../shared/mig.md)
- [Version matrix](../../versions.md)
- [Secrets policy](../../secrets.md)
- [Automation plan](../../automation-plan.md)
