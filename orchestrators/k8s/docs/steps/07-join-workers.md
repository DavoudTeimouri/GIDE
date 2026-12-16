## 7. Join Workers

GPU workers: Steps 3–5 done first (MIG instances Step 8/manual order).

```bash
sudo kubeadm join <api-endpoint>:6443 --token <bootstrap-token> \
  --discovery-token-ca-cert-hash sha256:<hash>
kubectl get nodes -o wide
journalctl -u kubelet -f   # on worker if issues
```

Labels/taints for GPU pools (isolation pools, Step 10A.1):

```bash
kubectl label node <gpu-worker> gpu=true
kubectl taint nodes <gpu-worker> gpu=true:NoSchedule   # dedicated pool only
```

**Customize:** labels/taints, `--node-ip` collection.

Confirm: workers Ready, CNI healthy node-to-node.

---
