# Kubernetes (K8s) setup guide — kubeadm cluster

Text-only manual guide, split into per-step files. No scripts, no
Ansible. Bare-metal hosts only. Vanilla upstream Kubernetes via
kubeadm, with all required components installed explicitly:
containerd, CNI, CoreDNS, kube-proxy, ingress, storage provisioner,
metrics-server, GPU Operator. Lightweight single-server clusters use
the K3s guide.

Supported GPU = any NVIDIA GPU that supports MIG on your driver
branch, in bare-metal worker nodes. GPU model never assumed.

**Customize every step:** defaults + Customize note per step.
Replace every `<placeholder>` with cluster values.

## Topology

```text
admins/workers --6443--> control-plane VIP/LB/DNS
                              |
        +---------------------+---------------------+
        |                     |                     |
  control-plane-1       control-plane-2       control-plane-3 (HA)
   (kubeadm)               (kubeadm)             (kubeadm)
        |                     |                     |
   kubelet 10250 <------ workers (containerd) ------+
        |
   GPU workers: pinned server/open driver + MIG + GPU Operator
   CNI: Calico/Cilium/Flannel   Ingress: ingress-nginx
   Storage: CSI/Longhorn        Metrics: metrics-server
```

## Steps

- [Step 00: record your plan first](steps/00-record-your-plan-first.md)
- [Step 01: operating system preparation all nodes](steps/01-operating-system-preparation-all-nodes.md)
- [Step 02: host prerequisites every node](steps/02-host-prerequisites-every-node.md)
- [Step 03: gpu drivers on gpu workers pinned serveropen](steps/03-gpu-drivers-on-gpu-workers-pinned-serveropen.md)
- [Step 04: container runtime containerd required component](steps/04-container-runtime-containerd-required-component.md)
- [Step 05: kubernetes packages kubeadmkubeletkubectl required](steps/05-kubernetes-packages-kubeadmkubeletkubectl-required.md)
- [Step 06: control plane required networkingdns addons](steps/06-control-plane-required-networkingdns-addons.md)
- [Step 07: join workers](steps/07-join-workers.md)
- [Step 08: required addons gpu ingress storage metrics](steps/08-required-addons-gpu-ingress-storage-metrics.md)
- [Step 09: firewall between bare metal nodes](steps/09-firewall-between-bare-metal-nodes.md)
- [Step 10: test gpu workloads](steps/10-test-gpu-workloads.md)
- [Step 11: advanced configuration and best practices](steps/11-advanced-configuration-and-best-practices.md)
- [Step 12: managing the cluster day 2](steps/12-managing-the-cluster-day-2.md)
- [Step 13: confirmation checklist](steps/13-confirmation-checklist.md)
- [Step 14: troubleshooting](steps/14-troubleshooting.md)

## References

- [Per-project GPU isolation](isolation.md)
- [Shared: NVIDIA driver](../../shared/nvidia-driver.md)
- [Shared: MIG](../../shared/mig.md)
- [Version matrix](../../versions.md)
