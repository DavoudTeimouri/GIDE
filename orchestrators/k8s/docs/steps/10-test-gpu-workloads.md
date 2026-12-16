## 10. Test GPU workloads

```yaml
apiVersion: v1
kind: Pod
metadata: {name: gpu-test}
spec:
  restartPolicy: Never
  containers:
    - name: cuda
      image: <cuda-sample-image>   # CUDA ≤ node driver CUDA
      command: ["nvidia-smi"]
      resources: {limits: {"nvidia.com/gpu": 1}}   # or nvidia.com/mig-<profile>: 1
```

```bash
kubectl apply -f workspace/orchestrators/k8s/manifests/gpu-test.yaml
kubectl logs gpu-test && kubectl delete pod gpu-test
```

Real workload next, with tolerations/labels from Step 7.
MIG pod shows only its MIG device.

**Customize:** image/CUDA, resource, tolerations.

Confirm: correct device/UUID, clean exit everywhere else is scheduling/toolkit.

---

---
