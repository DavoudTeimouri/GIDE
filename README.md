# GPU Infrastructure Deployment Engine

Provision GPU-accelerated virtual machines across hypervisors, with
per-GPU MIG control and NAT networking that keeps guest MAC addresses
inside the host.

## Hypervisors

- [KVM / libvirt](hypervisors/kvm/) — implemented. Guides:
  [MIG VMs](hypervisors/kvm/docs/mig-vm.md) ·
  [full-GPU VFIO](hypervisors/kvm/docs/full-vfio-vm.md) ·
  [NAT MAC hiding](hypervisors/kvm/docs/nat-mac-hiding.md) ·
  [Ubuntu host](hypervisors/kvm/docs/ubuntu-host.md)

## Layout

```
hypervisors/kvm/   Ansible playbooks + bash scripts + guides (see its README)
scripts/kvm.sh     entrypoint
```

Ansible prepares hosts, bash scripts drive the hypervisor. Add a new
hypervisor under `hypervisors/<name>/` with its own playbooks and scripts.

## Quick start (KVM)

```bash
cp hypervisors/kvm/config.example.yaml config.yaml   # edit BDFs, never commit
ansible-playbook -i <host>, hypervisors/kvm/ansible/site.yml
ansible-playbook -i <host>, hypervisors/kvm/ansible/deploy.yml -e config=config.yaml
./scripts/kvm.sh check
```

Requirements: Ubuntu host, IOMMU enabled, a supported NVIDIA GPU with
MIG support, Ansible + bash on the deploy host.
