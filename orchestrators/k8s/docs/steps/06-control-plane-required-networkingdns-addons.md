## 6. Control Plane + Required Networking/DNS Addons

### 6.1 kubeadm Init

Pick CNI + pod CIDR **before** init (must match CNI manifest):

```bash
sudo kubeadm init \
  --kubernetes-version <pinned-version> \
  --pod-network-cidr <pod-cidr> \
  --service-cidr <service-cidr> \
  --apiserver-advertise-address <this-control-plane-ip> \
  --control-plane-endpoint <api-endpoint>   # required for HA; harmless single-node
mkdir -p workspace/orchestrators/k8s/configs/kubeconfig
sudo cp /etc/kubernetes/admin.conf workspace/orchestrators/k8s/configs/kubeconfig/admin.conf
sudo chown "$(id -u):$(id -g)" workspace/orchestrators/k8s/configs/kubeconfig/admin.conf
chmod 600 workspace/orchestrators/k8s/configs/kubeconfig/admin.conf
export KUBECONFIG=workspace/orchestrators/k8s/configs/kubeconfig/admin.conf
kubectl get nodes
```

HA (3 control planes): init node 1 with endpoint, then
`kubeadm join --control-plane` on nodes 2–3 (cert key from node 1).
API endpoint needs LB/VIP/DNS reachable from all nodes + admins —
plain LAN DNS/IP, no publishing layer (record in Step 0).

kubeadm installs control plane + CoreDNS + kube-proxy automatically.
CNI does **not** auto-install — next step is mandatory.

### 6.2 CNI Plugin (Required) + Coredns Verify

```bash
kubectl apply -f <cni-manifest-for-your-plugin-and-pod-cidr>
kubectl get pods -n kube-system -w
kubectl get nodes
```

Choose one: Calico (network policy rich), Cilium (eBPF),
Flannel (simple, no policy by default). Record plugin + version +
pod CIDR match. CoreDNS: `kubectl get pods -n kube-system -l k8s-app=kube-dns`;
customize forwarders only if site DNS requires (still cluster-internal).

**Customize:** CNI product/version/CIDR, policy defaults,
kube-proxy mode (iptables default; IPVS only with kernel modules loaded).

Confirm: nodes Ready, CoreDNS Running, pod-to-pod ping works
(deploy a test pod on each node, ping across).

Save join commands securely (tokens/certs) — never commit.

---
