## 11. Advanced configuration and best practices

- **HA control plane** (3 nodes + LB endpoint) for production;
  etcd backups scheduled off-node, restore tested
  (`etcdctl snapshot`, kubeadm backup docs).
- **Version discipline:** same minor everywhere; upgrades one minor
  at a time, control plane first (kubeadm upgrade).
- **MIG lifecycle:** one owner; drain → recreate → test pod.
- **Observability:** metrics-server (8.4) + DCGM/Prometheus optional;
  stop exporters during driver/MIG surgery.
- **Security:** RBAC, token/cert rotation (`kubeadm certs renew`),
  Pod Security Standards, registry auth, firewall Step 9.
- **Networking policy:** Calico/Cilium NetworkPolicy if multi-tenant;
  default kubeadm+CNI allows pod↔pod — restrict deliberately.
- **Node tuning:** CPU/topology manager, hugepages — measured only.

---
