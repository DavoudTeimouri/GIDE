## 7. GPU Operator / device plugin + MIG exposure

Pick **one** path:

- **Operator (recommended):** device plugin + optional DCGM + MIG manager.
- **Manual:** Step 5 layouts + standalone device plugin only.

Operator pattern (driver already pinned in Step 3):

```bash
helm repo add nvidia https://helm.ngn.nvidia.com/nvidia
helm repo update
helm install gpu-operator nvidia/gpu-operator \
  --namespace gpu-operator --create-namespace \
  --version <chart-version> \
  -f workspace/orchestrators/k3s/helm-values/gpu-operator.yaml
kubectl get pods -n gpu-operator -w
kubectl describe node <hostname> | grep -i nvidia
```

- `driver.enabled=false`: manual pinned driver (Step 3) stays owner.
- `mig.strategy=single`: MIG pods request `nvidia.com/gpu: 1`.
- `mig.strategy=mixed`: pods request `nvidia.com/mig-<profile>: 1`;
  layouts owned by MIG manager ConfigMap (manual Step 5 then conflicts — don't combine).

**Customize:** chart version, component toggles, strategy,
tolerations (operator daemonsets must run on this node even if
tainted), CDI mode.

Confirm: operator pods Running; node allocatable
`nvidia.com/gpu` / `nvidia.com/mig-*` matches Step 0 exactly.

---
