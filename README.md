# GPU Infrastructure Deployment Engine

Provision GPU-accelerated virtual machines across hypervisors, with
per-GPU MIG control and NAT networking that keeps guest MAC addresses
inside the host.

## Current state

Manual setup guides only. Ansible playbooks and bash automation are
intentionally not included yet. They will be added after the manual
steps are confirmed on a target host.

## Hypervisors

- [KVM / libvirt](hypervisors/kvm/) — manual guide:
  [KVM manual setup](hypervisors/kvm/docs/manual-setup.md)

## Layout

```text
hypervisors/kvm/
  docs/manual-setup.md
  examples/
```

Add a new hypervisor manual under `hypervisors/<name>/docs/`.
