## 12. Managing the cluster (day-2)

```bash
kubectl get nodes -o wide && kubectl top nodes
kubectl get pods -A -o wide
journalctl -u kubelet -f
helm status gpu-operator -n gpu-operator
```

| Change | Method |
|---|---|
| Add worker | Steps 1–5 (+3 GPU) → join (7) → verify (8, 10) |
| Add control plane (HA) | join --control-plane (6.1) with endpoint + cert key |
| Change MIG layout | Drain → MIG owner change → test pod |
| Upgrade K8s | kubeadm upgrade, CP first, one minor at a time |
| Upgrade driver | Drain node → pinned reinstall (3) → reboot → test pod |
| Remove node | drain → delete node → `kubeadm reset` on host |

Reboot order per node: driver verify → MIG recreate (manual owner)
→ kubelet/containerd autostart → GPU resources → test pod.
Control plane reboot: etcd/apiserver via systemd; verify Ready.

---
