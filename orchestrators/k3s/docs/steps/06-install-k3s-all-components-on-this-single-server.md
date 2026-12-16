## 6. Install K3s — All Components on This Single Server

### 6.1 Server Install (Control Plane + Worker Combined)

```bash
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION=<pinned-version> sh -s - server \
  --tls-san <node-ip-or-dns> \
  --node-name <hostname>
sudo k3s kubectl get nodes
sudo cat /var/lib/rancher/k3s/server/node-token   # copy NOW to workspace/orchestrators/k3s/configs/ (chmod 600), never commit
```

This one command installs: API server, scheduler, controller,
embedded SQLite datastore (default) or etcd (`--cluster-init` for
embedded etcd on this node if you want it), kubelet (this node is
also worker by default), bundled containerd, flannel CNI,
CoreDNS, traefik ingress, servicelb, local-path storage.
No separate agent/worker install exists in single-server mode.

HA note: multi-server HA (3 control-plane nodes) is a different
topology — use the Kubernetes guide's HA pattern or K3s HA docs.
This guide stays single-server by design.

**Customize:** `--tls-san` (every IP/DNS used to reach API),
`--node-ip` (multi-homed hosts), `--disable traefik,servicelb`
(bring your own ingress/LB), `--disable local-storage` (own CSI),
`--cluster-init` (embedded etcd), `--data-dir`, marker-taint
(`--node-taint` to keep workloads off control plane — usually **not**
wanted single-server). Record final flags in Step 0 (no secrets).

### 6.2 Container Toolkit Merge + Restart

```bash
sudo nvidia-ctk runtime configure --runtime=containerd   # merge snippet into K3s containerd config
sudo systemctl restart k3s
sudo k3s kubectl get nodes,pods -A
```

### 6.3 Access

```bash
mkdir -p workspace/orchestrators/k3s/configs/kubeconfig
cp /etc/rancher/k3s/k3s.yaml workspace/orchestrators/k3s/configs/kubeconfig/k3s.yaml
chmod 600 workspace/orchestrators/k3s/configs/kubeconfig/k3s.yaml
export KUBECONFIG=workspace/orchestrators/k3s/configs/kubeconfig/k3s.yaml
kubectl get nodes
systemctl status k3s
journalctl -u k3s -f
```

Remote admin: copy kubeconfig to your workstation (protect it —
full cluster admin), or `ssh <host> kubectl ...`. API reachable at
Step 0 endpoint directly on LAN (firewall Step 9).

Confirm: the single node `Ready` (roles control-plane,master),
system pods Running, flannel/CoreDNS healthy.

---
