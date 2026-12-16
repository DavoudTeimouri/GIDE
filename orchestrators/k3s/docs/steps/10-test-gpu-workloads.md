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
kubectl apply -f workspace/orchestrators/k3s/manifests/gpu-test.yaml
kubectl logs gpu-test
kubectl delete pod gpu-test
```

Then your real workload. MIG pod shows only its MIG device.

**Customize:** image/CUDA tag, resource name/count per Step 0.

Confirm: correct UUID/profile, clean exit. Pending → Step 7
resources; no device → Step 4/7 toolkit; driver error → Step 3.

---

---
