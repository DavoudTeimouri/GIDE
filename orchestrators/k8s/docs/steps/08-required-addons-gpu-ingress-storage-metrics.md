## 8. Required Addons: GPU, Ingress, Storage, Metrics

Install each explicitly; none come with kubeadm.

### 8.1 GPU Operator (Device Plugin + MIG Owner Choice)

Manual MIG (if operator MIG manager unused): follow the shared
`docs/shared/mig.md` guide for per-GPU on/off, profile listing,
instance creation with `-C`, and reboot behavior.

Operator:

```bash
helm repo add nvidia https://helm.ngn.nvidia.com/nvidia && helm repo update
helm install gpu-operator nvidia/gpu-operator \
  --namespace gpu-operator --create-namespace \
  --version <chart-version> \
  -f workspace/orchestrators/k8s/helm-values/gpu-operator.yaml
kubectl get pods -n gpu-operator -w
kubectl describe node <gpu-worker> | grep -i nvidia
```

`driver.enabled=false` (Step 3 pinned driver stays). Strategy:
`single` → `nvidia.com/gpu: 1`; `mixed` → `nvidia.com/mig-<profile>: 1`
with operator owning layouts. One owner only (manual XOR manager).

### 8.2 Ingress Controller (Required)

```bash
helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx
helm install ingress-nginx ingress-nginx/ingress-nginx \
  --namespace ingress-nginx --create-namespace \
  --version <chart-version>
kubectl get pods -n ingress-nginx
```

(Or Cilium/Traefik/custom per CNI choice — exactly one ingress class
by default.) Customize: LoadBalancer IP from LAN pool
(metalLB) or NodePort + external records, TLS via cert-manager,
class annotations. Pods publish via Ingress → Service → Pod on node IPs.

### 8.3 Storage Provisioner (Required)

Pick one CSI (Longhorn, NFS-CSI, local-path equivalent, cloud CSI)
per its docs, pin version, set exactly one default class:

```bash
kubectl get storageclass
kubectl patch storageclass <chosen> -p '{"metadata":{"annotations":{"storageclass.kubernetes.io/is-default-class":"true"}}}'
```

Test PVC bind + write from a pod. Customize: replicas/node paths,
retention/reclaim policy.

### 8.4 Metrics Server (Required for `kubectl Top`)

```bash
kubectl apply -f <metrics-server-manifest-for-your-version>
kubectl top nodes
```

Customize: metrics-server args (`--kubelet-insecure-tls` only lab),
HPA needs it.

Confirm: GPU resources match Step 0; ingress host serves test app;
PVC binds; `kubectl top` works.

---
