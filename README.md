# GPU Infrastructure Deployment Engine

Provision GPU-accelerated virtual machines across hypervisors, with
per-GPU MIG control and flexible VM networking (NAT, bridge, isolated).

Text-only manual guides. No scripts, no Ansible automation yet —
automation follows after the manual steps are confirmed on a host.

## Hypervisors

- [KVM / libvirt](hypervisors/kvm/docs/manual-setup.md) — step-by-step
  manual setup: OS preparation, tools, storage/network, management,
  templates, GPU/MIG, VM creation, VM changes.
