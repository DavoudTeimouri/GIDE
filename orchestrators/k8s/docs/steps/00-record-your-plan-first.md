## 0. Record your plan first

| Item | Your value |
|---|---|
| OS + version (all nodes) | `<e.g. Ubuntu Server 24.04 LTS>` |
| Kubernetes version (pin one) | `<v1.xx.y>` |
| Control-plane nodes | `<hostnames/IPs; 1 lab or 3 HA>` |
| Worker nodes (incl. GPU) | `<hostnames/IPs>` |
| API endpoint | `<https://<api-vip-or-dns>:6443>` |
| Pod CIDR / Service CIDR | `<per CNI, e.g. 10.244.0.0/16 / 10.96.0.0/12>` |
| CNI plugin (required) | `<Calico / Cilium / Flannel>` |
| Container runtime (required) | `<containerd>` |
| Ingress controller (required) | `<ingress-nginx / custom>` |
| Storage provisioner (required) | `<CSI / Longhorn / local-path-equivalent>` |
| Metrics (required) | `<metrics-server>` |
| GPU driver branch (GPU workers) | `<pinned server/open branch>` |
| GPU exposure mode | `<whole-GPU / MIG>` |

GPU plan per worker:

| Node | GPU index | MIG on/off | MIG layout | Pod GPU resource |
|---|---|---|---|---|
| `<worker>` | 0 | on | `<profile×n>` | `nvidia.com/mig-<profile>` |
| `<worker>` | 1 | off | none | `nvidia.com/gpu` |

Required-components checklist (install in this order):
containerd (4) → kube packages (5) → control plane (6) → CNI+CoreDNS
(6) → workers (7) → GPU operator (8) → ingress (8) → storage (8) →
metrics (8) → firewall (9). Skipping CNI/ingress/storage leaves a
cluster that starts but cannot run workloads properly.

Confirm: versions pinned, HA decided, CIDRs don't overlap LAN,
project allocation in `docs/isolation.md` (quotas sum ≤ allocatable),
every component row has a chosen product + version.

---
