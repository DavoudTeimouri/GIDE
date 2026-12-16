## 12. Managing the Single Server (Day-2)

```bash
kubectl get nodes -o wide && kubectl top nodes
kubectl get pods -A -o wide
systemctl status k3s && journalctl -u k3s -f
helm status gpu-operator -n gpu-operator
```

| Change | Method |
|---|---|
| Upgrade K3s | Same pinned channel, one minor at a time (K3s upgrade docs), verify Ready |
| Upgrade driver | Drain GPU pods → pinned reinstall (Step 3) → reboot host → test pod |
| Change MIG layout | Drain → recreate (owner per Step 7) → test pod |
| Change components | Edit K3s service flags/config, restart `k3s`, verify pods |
| Reinstall | Uninstall script/service per K3s docs, wipe `/var/lib/rancher/k3s`, redo Step 6 (token/Data loss — backup first) |

Reboot order: `nvidia-smi` verify → MIG recreate (manual owner) →
`k3s` autostarts → GPU resources return → test pod.

---
