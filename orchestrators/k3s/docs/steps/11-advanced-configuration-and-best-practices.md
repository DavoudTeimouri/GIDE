## 11. Advanced Configuration and Best Practices

- **Pin everything:** K3s, operator, toolkit, driver branch.
  Upgrade as a compatible set (matrix check before each bump).
- **MIG lifecycle:** one owner (Step 5/7). Layout changes: drain
  GPU pods → recreate → test pod.
- **Backups:** K3s etcd snapshots (`k3s etcd-snapshot`, scheduled
  per K3s docs; SQLite default has no etcd snapshotting — choose
  `--cluster-init` embedded etcd if snapshots matter). Store off-host.
- **Single-node risks:** no HA — host failure = cluster down.
  Record accepted risk; test restore on spare host if uptime matters.
- **Observability:** DCGM exporter (operator) + Prometheus optional;
  stop exporters during driver/MIG surgery (they hold GPU handles).
- **Security:** kubeconfig = root-equivalent (protect copies),
  RBAC per namespace, firewall Step 9, image registry auth if needed.
- **Node tuning:** hugepages/NUMA only with measured need; record changes.

---
