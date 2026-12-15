# KVM Backend

Ubuntu + KVM/libvirt + supported NVIDIA GPUs. Ansible prepares the host,
bash scripts (`scripts/`) drive MIG/VFIO/NAT, Ansible deploys VMs.

## Layout

```
ansible/site.yml              host prep (packages, IOMMU, NAT network)
ansible/deploy.yml            MIG + VFIO bind + VM define (uses ../config.yaml)
ansible/tasks/                kvm.yml · iommu.yml · nat-network.yml
ansible/templates/domain.xml.j2
scripts/mig.sh  vfio.sh  net.sh
config.example.yaml           8-GPU example inventory (copy to config.yaml)
docs/  examples/
```

## Usage

```bash
cp config.example.yaml config.yaml            # real BDFs from target host
ansible-playbook -i <host>, ansible/site.yml
ansible-playbook -i <host>, ansible/deploy.yml -e config=config.yaml
scripts/mig.sh list 0
scripts/vfio.sh bind 0000:18:00.1 --yes
scripts/net.sh check
```

Guides: [mig-vm](docs/mig-vm.md) · [full-vfio-vm](docs/full-vfio-vm.md) ·
[nat-mac-hiding](docs/nat-mac-hiding.md) · [ubuntu-host](docs/ubuntu-host.md)
