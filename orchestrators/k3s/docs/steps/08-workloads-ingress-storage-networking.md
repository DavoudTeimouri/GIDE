## 8. Workloads, ingress, storage, networking

Single-node defaults already installed (6.1): traefik ingress,
ServiceLB, local-path. Customize explicitly:

- **Ingress:** keep traefik or `--disable traefik` + own ingress.
  Hosts/TLS per Ingress objects; LAN clients reach node IP:80/443.
- **ServiceLB:** publishes LoadBalancer IPs from node — customize
  IP range to free LAN addresses, or disable + use NodePort/Ingress only.
- **Storage:** `local-path` default class (`/var/lib/rancher/k3s/storage`).
  Customize `storageClassName` (Longhorn/NFS) if persistence needs it.
- **Pod networking:** flannel pod CIDR on this node; hostNetwork pods
  share LAN IP (use sparingly, record why).
- **GPU scheduling/isolation:** single node holds all GPUs —
  per-project isolation is namespace quota + RBAC + MIG profiles
  (Step 10A). Taints do not help single-node; quotas do.

Verify: plain nginx pod via ingress, PVC binds on local-path,
GPU test pod (Step 9) schedules on this node.

---
