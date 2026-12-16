# K3s setup guide — single server

Text-only manual guide, split into per-step files. No scripts, no
Ansible. Single physical server runs all K3s components (control
plane + worker, bundled containerd/flannel/CoreDNS/traefik/
servicelb/local-path). No virtualization layer. Larger clusters use
the Kubernetes guide.

Supported GPU = any NVIDIA GPU that supports MIG on your driver
branch, installed directly in this server. GPU model never assumed.

**Customize every step:** defaults + Customize note per step.
Replace every `<placeholder>` with host values.

## Topology

```text
LAN clients
    |
 gpuhost01 (single bare-metal server)
    |- k3s server: API 6443, scheduler, controller, SQLite/etcd
    |- worker (same node): kubelet, bundled containerd
    |- flannel CNI, CoreDNS, traefik ingress, ServiceLB
    |- local-path storage
    '- GPU Operator + MIG instances (nvidia-smi) -> pods
```

## Steps

- [Step 00: record your plan first](steps/00-record-your-plan-first.md)
- [Step 01: operating system preparation](steps/01-operating-system-preparation.md)
- [Step 02: host prerequisites kernel sysctl](steps/02-host-prerequisites-kernel-sysctl.md)
- [Step 03: gpu drivers pinned serveropen host only](steps/03-gpu-drivers-pinned-serveropen-host-only.md)
- [Step 04: container toolkit bundled containerd](steps/04-container-toolkit-bundled-containerd.md)
- [Step 05: mig preparation on this server](steps/05-mig-preparation-on-this-server.md)
- [Step 06: install k3s all components on this single server](steps/06-install-k3s-all-components-on-this-single-server.md)
- [Step 07: gpu operator device plugin mig exposure](steps/07-gpu-operator-device-plugin-mig-exposure.md)
- [Step 08: workloads ingress storage networking](steps/08-workloads-ingress-storage-networking.md)
- [Step 09: firewall single host lan facing](steps/09-firewall-single-host-lan-facing.md)
- [Step 10: test gpu workloads](steps/10-test-gpu-workloads.md)
- [Step 11: advanced configuration and best practices](steps/11-advanced-configuration-and-best-practices.md)
- [Step 12: managing the single server day 2](steps/12-managing-the-single-server-day-2.md)
- [Step 13: confirmation checklist](steps/13-confirmation-checklist.md)
- [Step 14: troubleshooting](steps/14-troubleshooting.md)

## References

- [Per-project GPU isolation](isolation.md)
- [Shared: NVIDIA driver](../../shared/nvidia-driver.md)
- [Shared: MIG](../../shared/mig.md)
- [Version matrix](../../versions.md)
