# Kubernetes (K8s) setup guide — kubeadm cluster

Text-only, step-by-step manual guide. No scripts, no Ansible, no
automation in this phase. Follow the steps in order. Confirm each
expected result before moving on.

> **Scope:** bare-metal hosts only. Vanilla upstream Kubernetes
> via **kubeadm**, with **all
> required components installed explicitly**: containerd runtime,
> CNI plugin, CoreDNS (kubeadm addon), kube-proxy, ingress,
> storage provisioner, metrics, GPU Operator. Nothing is bundled —
> each required component gets its own step below.
> Lightweight single-server clusters use the K3s guide instead.

> **How to customize every step:** default value/command first,
> then a **Customize** note: what to change, where it lives, how to
> check it. Replace every `<placeholder>` with cluster values.
> MIG IDs, IPs, versions, and secrets come from your target
> cluster — never copy them from another machine.

Supported GPU = any NVIDIA GPU that supports MIG on your driver
branch, in bare-metal worker nodes. GPU model is never assumed.

---

## 0. Record your plan first

| Item | Your value |
|---|---|
| OS + version (all nodes) | `<e.g. Ubuntu Server 24.04 LTS>` |
| Kubernetes version (pin one) | `<v1.xx.y>` |
| Control-plane nodes | `<hostnames/IPs; 1 lab or 3 HA>` |
| Worker nodes (incl. GPU) | `<hostnames/IPs>` |
| API endpoint | `<https://<api-vip-or-dns>:6443>` |
| Pod CIDR / Service CIDR | `<per CNI, e.g. 10.244.0.0/16 / 10.96.0.0/12>` |
| CNI plugin (required) | `<Calico / Cilium / Flannel>` |
| Container runtime (required) | `<containerd>` |
| Ingress controller (required) | `<ingress-nginx / custom>` |
| Storage provisioner (required) | `<CSI / Longhorn / local-path-equivalent>` |
| Metrics (required) | `<metrics-server>` |
| GPU driver branch (GPU workers) | `<pinned server/open branch>` |
| GPU exposure mode | `<whole-GPU / MIG>` |

GPU plan per worker:

| Node | GPU index | MIG on/off | MIG layout | Pod GPU resource |
|---|---|---|---|---|
| `<worker>` | 0 | on | `<profile×n>` | `nvidia.com/mig-<profile>` |
| `<worker>` | 1 | off | none | `nvidia.com/gpu` |

Required-components checklist (install in this order):
containerd (4) → kube packages (5) → control plane (6) → CNI+CoreDNS
(6) → workers (7) → GPU operator (8) → ingress (8) → storage (8) →
metrics (8) → firewall (9). Skipping CNI/ingress/storage leaves a
cluster that starts but cannot run workloads properly.

Confirm: versions pinned, HA decided, CIDRs don't overlap LAN,
project allocation in 10A.1 (quotas sum ≤ allocatable),
every component row has a chosen product + version.

---

## 1. Operating system preparation (all nodes)

Famous supported server distros:

| Distro | Guidance |
|---|---|
| Ubuntu Server LTS | 24.04 LTS (22.04 LTS works) |
| Debian | 12 (bookworm) |
| RHEL / Rocky / AlmaLinux | 9.x |

Minimal server + OpenSSH per node, bare metal. Unique hostname,
static LAN IP/reservation, SSH keys, time sync. Swap **off**
(required): `swapoff -a`, remove swap from `/etc/fstab`.
Update once, reboot:

```bash
cat /etc/os-release && hostname && ip -br addr
sudo apt update && sudo apt upgrade -y   # RHEL: sudo dnf update -y
sudo reboot
free -h   # swap off
```

BIOS: VT-x/AMD-V on. Kernel IOMMU parameters are **not** required
for bare-metal cluster nodes in this guide.

**Customize:** hostnames, IPs, mirrors (OS + image registries), NTP.

Confirm: nodes reachable by name/IP, swap off, clocks synced.

---

## 2. Host prerequisites (every node)

```bash
cat <<'EOF' | sudo tee /etc/modules-load.d/k8s.conf
overlay
br_netfilter
EOF
sudo modprobe overlay br_netfilter

cat <<'EOF' | sudo tee /etc/sysctl.d/99-kubernetes-cri.conf
net.bridge.bridge-nf-call-iptables  = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.ipv4.ip_forward                 = 1
EOF
sudo sysctl --system
```

Host networking: static IPs on LAN NICs, routes via site gateway
(OS-level, Step 1). Node↔node traffic flows directly between node
IPs directly (switch/router only forwards IP packets; pod overlay
is carried by CNI encapsulation/routing between node IPs).

**Customize:** sysctl per CNI choice; multi-homed nodes need
`--node-ip` discipline (Step 5 kubelet args).

Confirm: forwarding=1, modules loaded.

---

## 3. GPU drivers on GPU workers — pinned server/open

**Official NVIDIA repositories (use these — pin branch/version, verify signatures):**

| Component | Official source |
|---|---|
| Server driver + open modules | NVIDIA datacenter/CUDA repo for your distro (`developer.download.nvidia.com/compute/cuda/repos/<distro>/x86_64/`), repo registration + GPG key per NVIDIA datacenter-driver docs; distro vendor packages pinned to `<branch>` acceptable, third-party auto repos not |
| Container toolkit | `https://nvidia.github.io/libnvidia-container/<distro>/nvidia-container-toolkit.list` + key `https://nvidia.github.io/libnvidia-container/gpgkey` |
| GPU Operator (Helm) | `helm repo add nvidia https://helm.ngn.nvidia.com/nvidia` |
| Fabric Manager / persistenced | Same `<branch>` from the NVIDIA driver repo above |

Register signed repo first (Ubuntu pattern; take current distro/key values from NVIDIA docs, store downloads under workspace tmp):

```bash
curl -fsSL https://developer.download.nvidia.com/compute/cuda/repos/<distro>/x86_64/cuda-keyring_1.1-1_all.deb -o /workspace/orchestrators/k8s/tmp/cuda-keyring.deb
sudo dpkg -i /workspace/orchestrators/k8s/tmp/cuda-keyring.deb
sudo apt update
apt-cache policy nvidia-driver-<branch>
```

RHEL family: official `.repo` + NVIDIA GPG key per NVIDIA docs (`dnf config-manager`), then same pinned packages. Record repo + branch in Step 0.

Pinned model (host-only, no auto-install, open modules, Fabric
Manager, hold). Run only on GPU workers; control-plane-only nodes
need no NVIDIA driver.

```bash
uname -r
mokutil --sb-state 2>/dev/null || true
lspci -Dnn | grep -i nvidia
lsmod | grep nouveau || echo "nouveau not loaded"
sudo tee /etc/modprobe.d/blacklist-nouveau.conf >/dev/null <<'EOF'
blacklist nouveau
options nouveau modeset=0
EOF
sudo update-initramfs -u
sudo apt update
sudo apt install -y linux-headers-$(uname -r) build-essential dkms
sudo apt install -y nvidia-driver-<branch> nvidia-open-kernel-modules-<branch>   # official NVIDIA repo, pinned
sudo apt install -y nvidia-fabricmanager-<branch>   # fabric GPUs
sudo apt install -y nvidia-persistenced
apt-mark hold nvidia-driver-<branch> nvidia-open-kernel-modules-<branch> nvidia-fabricmanager-<branch>
sudo systemctl start nvidia-fabricmanager nvidia-persistenced
nvidia-smi && nvidia-smi -L
```

Expected: all GPUs listed, open flavor, pinned version. Bare-metal
MIG containers need no AI Enterprise license.

**Customize:** `<branch>`, Secure Boot/MOK, Fabric Manager need.

Confirm: `nvidia-smi` clean on every GPU worker.

---

## 4. Container runtime — containerd (required component)

kubeadm does not bundle a runtime. Install system containerd:

```bash
sudo apt update
sudo apt install -y containerd
sudo mkdir -p /etc/containerd
containerd config default | sudo tee /etc/containerd/config.toml >/dev/null
sudo sed -i 's/SystemdCgroup = false/SystemdCgroup = true/' /etc/containerd/config.toml
sudo systemctl enable --now containerd
ctr version
```

GPU workers additionally: NVIDIA Container Toolkit, configured into
containerd (operator/CDI may refine later, Step 8):

```bash
distribution=$(. /etc/os-release; echo $ID)$VERSION_ID
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/nvidia-container-toolkit.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt update && sudo apt install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=containerd
sudo systemctl restart containerd
```

**Customize:** containerd version pin, registry mirrors/auth
(`/etc/containerd/certs.d/`), CDI vs runtime hooks (Step 8),
`SystemdCgroup=true` must match kubelet cgroup driver (Step 5).

Confirm: containerd active, systemd cgroups, toolkit recorded.

---

## 5. Kubernetes packages — kubeadm/kubelet/kubectl (required)

Pin one version on **all** nodes. Add pkgs.k8s.io repo for that
minor (per Kubernetes install docs), then Ubuntu/Debian pattern:

```bash
sudo apt update
sudo apt install -y kubelet=<version>-<repo-rev> kubeadm=<version>-<repo-rev> kubectl=<version>-<repo-rev>
sudo apt-mark hold kubelet kubeadm kubectl
sudo systemctl enable kubelet   # starts after join/init
kubeadm version && kubectl version --client
```

RHEL: `dnf install kubelet-<version> kubeadm-<version> kubectl-<version>`
+ versionlock. Exact revision syntax: `apt-cache madison kubeadm`.

**Customize:** version/revision pin, hold/lock, kubelet extra args
(`/etc/sysconfig/kubelet` RHEL; systemd drop-in Ubuntu) e.g.
`--node-ip=<node-lan-ip>` on multi-homed nodes.

Confirm: three tools agree on version on every node.

---

## 6. Control plane + required networking/DNS addons

### 6.1 kubeadm init

Pick CNI + pod CIDR **before** init (must match CNI manifest):

```bash
sudo kubeadm init \
  --kubernetes-version <pinned-version> \
  --pod-network-cidr <pod-cidr> \
  --service-cidr <service-cidr> \
  --apiserver-advertise-address <this-control-plane-ip> \
  --control-plane-endpoint <api-endpoint>   # required for HA; harmless single-node
mkdir -p /workspace/orchestrators/k8s/configs/kubeconfig
sudo cp /etc/kubernetes/admin.conf /workspace/orchestrators/k8s/configs/kubeconfig/admin.conf
sudo chown "$(id -u):$(id -g)" /workspace/orchestrators/k8s/configs/kubeconfig/admin.conf
chmod 600 /workspace/orchestrators/k8s/configs/kubeconfig/admin.conf
export KUBECONFIG=/workspace/orchestrators/k8s/configs/kubeconfig/admin.conf
kubectl get nodes
```

HA (3 control planes): init node 1 with endpoint, then
`kubeadm join --control-plane` on nodes 2–3 (cert key from node 1).
API endpoint needs LB/VIP/DNS reachable from all nodes + admins —
plain LAN DNS/IP, no publishing layer (record in Step 0).

kubeadm installs control plane + CoreDNS + kube-proxy automatically.
CNI does **not** auto-install — next step is mandatory.

### 6.2 CNI plugin (required) + CoreDNS verify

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

## 7. Join workers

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

## 8. Required addons: GPU, ingress, storage, metrics

Install each explicitly; none come with kubeadm.

### 8.1 GPU Operator (device plugin + MIG owner choice)

Manual MIG first if operator MIG manager unused:

```bash
sudo nvidia-smi -i <gpu-index> -mig 1
nvidia-smi mig -lgip -i <gpu-index> && nvidia-smi mig -lgipp -i <gpu-index>
sudo nvidia-smi mig -i <gpu-index> -cgi <profile-id>,... -C
nvidia-smi -L
# MIG-off: nvidia-smi mig -i <n> -dgi; nvidia-smi -i <n> -mig 0
```

Operator:

```bash
helm repo add nvidia https://helm.ngn.nvidia.com/nvidia && helm repo update
helm install gpu-operator nvidia/gpu-operator \
  --namespace gpu-operator --create-namespace \
  --version <chart-version> \
  -f /workspace/orchestrators/k8s/helm-values/gpu-operator.yaml
kubectl get pods -n gpu-operator -w
kubectl describe node <gpu-worker> | grep -i nvidia
```

`driver.enabled=false` (Step 3 pinned driver stays). Strategy:
`single` → `nvidia.com/gpu: 1`; `mixed` → `nvidia.com/mig-<profile>: 1`
with operator owning layouts. One owner only (manual XOR manager).

### 8.2 Ingress controller (required)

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

### 8.3 Storage provisioner (required)

Pick one CSI (Longhorn, NFS-CSI, local-path equivalent, cloud CSI)
per its docs, pin version, set exactly one default class:

```bash
kubectl get storageclass
kubectl patch storageclass <chosen> -p '{"metadata":{"annotations":{"storageclass.kubernetes.io/is-default-class":"true"}}}'
```

Test PVC bind + write from a pod. Customize: replicas/node paths,
retention/reclaim policy.

### 8.4 Metrics server (required for `kubectl top`)

```bash
kubectl apply -f <metrics-server-manifest-for-your-version>
kubectl top nodes
```

Customize: metrics-server args (`--kubelet-insecure-tls` only lab),
HPA needs it.

Confirm: GPU resources match Step 0; ingress host serves test app;
PVC binds; `kubectl top` works.

---

## 9. Firewall between bare-metal nodes

Node IPs are LAN-reachable by design; firewall scopes flows:

| Port | From → To | Purpose |
|---|---|---|
| 6443/TCP | admins/workers → control plane | API |
| 2379–2380/TCP | control plane ↔ control plane | etcd (HA) |
| 10250/TCP | control plane → all nodes | kubelet |
| 10259/TCP, 10257/TCP | control-plane internal | scheduler/cmgr |
| CNI ports (Flannel 8472/UDP; Calico/Cilium per docs) | node ↔ node | overlay |
| 80/443/TCP | clients → ingress publish IP | workloads |

UFW (Ubuntu) / firewalld (RHEL) per node, sources scoped to cluster
CIDRs/admin subnets where possible. etcd/kubelet never WAN-open.

**Customize:** CNI port set, API/ingress source CIDRs, LB IP pool.

Confirm after enable: nodes Ready, cross-node pod ping still works.

---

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
kubectl apply -f /workspace/orchestrators/k8s/manifests/gpu-test.yaml
kubectl logs gpu-test && kubectl delete pod gpu-test
```

Real workload next, with tolerations/labels from Step 7.
MIG pod shows only its MIG device.

**Customize:** image/CUDA, resource, tolerations.

Confirm: correct device/UUID, clean exit everywhere else is scheduling/toolkit.

---

## 10A. User/project isolation: block all-GPU access, assign per-namespace GPU quotas

Requirement: multiple users/projects initial their workloads, none
may grab every GPU. Each project gets a **namespace with a GPU
quota**, its own **RBAC role/group**, and (for per-project MIG
slicing) a **dedicated MIG profile pool**. Enforcement is layered —
all four layers together; any single layer alone is bypassable by a
user who can edit pods in `default`:

| Layer | Stops | Mechanism (this section) |
|---|---|---|
| 1. RBAC | User touching other namespaces / cluster config | RoleBinding per project (10A.2) |
| 2. ResourceQuota | Namespace exceeding its total GPU count | `ResourceQuota` with `requests.nvidia.com/gpu` (10A.3) |
| 3. Device plugin allocation | Two projects claiming same device; MIG profile over-subscription | plugin counts devices; quota+mixed strategy (10A.4) |
| 4. Admission policy (recommended) | Pods without limits, `hostPath`/privileged escapes, wrong node | PodSecurity + optional webhook gate (10A.5) |

Honest limit: quotas bound *counts*, not fairness over time. A
project inside quota can still run long jobs and starve others
until they finish. Time fairness needs PriorityClasses +
preemption/queueing (Step 11). RBAC note: kubeadm clusters usually
front users with OIDC/LDAP/exec-auth — `<group>` placeholders below
are your IdP groups (or user/SA names without an IdP).

### 10A.1 Design the allocation table (Step 0 extension)

Record per project BEFORE creating anything:

| Project (namespace) | Owner/group | Whole-GPU quota | MIG profile quota | Node pool |
|---|---|---|---|---|
| `<team-a>` | `<group-a>` | `<n>` | `<profile>: <n>` | `<gpu-pool=a nodes>` |
| `<team-b>` | `<group-b>` | `<n>` | none | `<gpu-pool=b nodes>` |

Node pools (labels) are the physical half of isolation:
`kubectl label node <n> gpu-pool=<a|b>` + `nodeSelector` in
project pods (10A.5) so team-a pods cannot land on team-b GPUs
even if counts were mis-set.

Sum of quotas per resource must be **≤ allocatable** per pool
(headroom unallocated on purpose). Example: 8-GPU pool-a,
team-a quota=3; pool-b similarly split.
With MIG mixed strategy, quota per `nvidia.com/mig-<profile>`
resource separately; profiles are **not fungible** (a 1g quota
cannot spend 3g capacity).

MIG corollary: for hard per-project performance isolation, give
each project its **own MIG profiles** (Step 5 layouts split by
project, mixed strategy 10A.4). Quota alone on whole GPUs gives
count isolation; MIG gives memory/compute isolation per pod.

### 10A.2 Namespaces + RBAC per project

```bash
kubectl create namespace <team-a>
kubectl create namespace <team-b>
kubectl create rolebinding <team-a>-dev --namespace=<team-a> --group=<group-a> --role=admin
kubectl create rolebinding <team-b>-dev --namespace=<team-b> --group=<group-b> --role=admin
kubectl get rolebinding -n <team-a>
```

Customize: built-in `admin` (namespace-scoped, cannot create
namespaces/clusterroles/quota — correct default), or a custom
Role excluding `pods/exec`, secrets, or quota objects for
stronger isolation. **Never** bind project users to
`cluster-admin` or `edit` in `kube-system`/`gpu-operator`.
Operator/GPU config stays admin-only (Step 12 day-2).

Verify: `kubectl auth can-i create pods -n <team-b> --as=<user-a>`
returns `no`; in own namespace returns `yes`.

### 10A.3 ResourceQuota — the hard GPU ceiling per namespace

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: gpu-quota
  namespace: <team-a>
spec:
  hard:
    requests.nvidia.com/gpu: "3"          # whole-GPU ceiling (MIG-off/single strategy)
    requests.nvidia.com/mig-1g.18gb: "4"  # per-profile ceilings (mixed; rename to your profiles)
    requests.cpu: "32"
    requests.memory: "128Gi"
    pods: "50"
```

```bash
cp /workspace/orchestrators/k8s/manifests/gpu-quota.example.yaml /workspace/orchestrators/k8s/tmp/gpu-quota-<team-a>.yaml
kubectl apply -f /workspace/orchestrators/k8s/tmp/gpu-quota-<team-a>.yaml
kubectl describe quota -n <team-a>
rm /workspace/orchestrators/k8s/tmp/gpu-quota-<team-a>.yaml
```

Rules:

- Quota counts **requests** summed over pods in the namespace.
  Pods without GPU requests cost 0 — always set limits=requests
  for GPU containers (10A.5) or quota is bypassed by limit-only pods.
- Extended resources (`nvidia.com/*`) are quota-able **only if**
  the device plugin advertises them as extended resources counted
  by scheduler (GPU Operator does). Verify name spelling matches
  `kubectl describe node` allocatable exactly.
- Quota does not reserve devices — it caps admission. Two projects
  each quota=3 on 8 GPUs can still contend; scheduler picks what fits.
- Lowering quota below current use blocks *new* pods, does not evict running ones.

Customize: numbers per allocation table, add/remove MIG profile
keys, CPU/memory/pod caps.

Verify: project at quota → next GPU pod stays `Forbidden`
(`kubectl describe pod` shows exceeded quota); other namespace unaffected.

### 10A.4 MIG strategy choice for isolation

| Need | Strategy (Step 8) | Quota keys |
|---|---|---|
| Simple count split, whole GPUs | single / MIG-off | `nvidia.com/gpu` |
| Per-project slices, mixed sizes | `mixed` + migManager layouts per project | `nvidia.com/mig-<profile>` per profile |
| One profile for everyone | `single` with that profile | `nvidia.com/gpu` (plugin renames) |

Mixed layouts are owned by migManager ConfigMap: changing a
project's slice size = drain its pods → edit layout → recreate
instances → test pod (Step 12). Manual layouts and migManager
must not both own the same GPU.

### 10A.5 Pod rules users must follow (publish as project template)

```yaml
resources:
  limits: {nvidia.com/gpu: 1}       # exactly the slice granted; =requests
  requests: {nvidia.com/gpu: 1}
nodeSelector: {gpu-pool: <a>}        # pin to project's pool; omit only for shared pool
```

Plus: no `privileged`, no `hostPath`, no `hostNetwork/hostPID`
unless admin-approved; PodSecurityStandards `restricted` label on
namespace (`pod-security.kubernetes.io/enforce=restricted`) blocks
privileged pods at admission. Optional strict gate (Kyverno/OPA/
validating webhook): reject GPU pods missing limits or exceeding
namespace's annotated max-per-pod. Customize the max-per-pod
(e.g. team-a pods ≤1 GPU even if quota=3, stopping one pod hogging
a project's whole budget) as an annotation consumed by the webhook.

Confirm end-to-end:

- [ ] User A pod in team-a at quota succeeds; one more GPU pod Forbidden.
- [ ] User A cannot access team-b namespace or gpu-operator.
- [ ] MIG pod shows only its profile; quota counts per-profile.
- [ ] Privileged pod in project namespace rejected (PSS restricted).

---

## 11. Advanced configuration and best practices

- **HA control plane** (3 nodes + LB endpoint) for production;
  etcd backups scheduled off-node, restore tested
  (`etcdctl snapshot`, kubeadm backup docs).
- **Version discipline:** same minor everywhere; upgrades one minor
  at a time, control plane first (kubeadm upgrade).
- **MIG lifecycle:** one owner; drain → recreate → test pod.
- **Observability:** metrics-server (8.4) + DCGM/Prometheus optional;
  stop exporters during driver/MIG surgery.
- **Security:** RBAC, token/cert rotation (`kubeadm certs renew`),
  Pod Security Standards, registry auth, firewall Step 9.
- **Networking policy:** Calico/Cilium NetworkPolicy if multi-tenant;
  default kubeadm+CNI allows pod↔pod — restrict deliberately.
- **Node tuning:** CPU/topology manager, hugepages — measured only.

---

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

## 13. Confirmation checklist

- [ ] Swap off, sysctl ok, nodes Ready with CNI + CoreDNS (1–2, 6–7).
- [ ] containerd systemd-cgroup + toolkit consistent (4).
- [ ] GPU nodes pinned server/open driver (3); MIG owner single (8).
- [ ] Required addons up: CNI, ingress, storage (default class), metrics (8).
- [ ] Firewall scoped per Step 9; cross-node pods work.
- [ ] GPU test pod passes (10); backups/upgrade path understood (11).
- [ ] Project isolation: quota Forbidden at ceiling, cross-namespace
      RBAC denied, pool labels + PSS restricted (10A).

## 14. Troubleshooting

| Symptom | Check (step) |
|---|---|
| Node NotReady | CNI installed + CIDR match (6), kubelet logs (7) |
| Join token/hash fails | Fresh token, time sync, API endpoint (6–7) |
| Pod Pending (GPU) | Resource names/counts (8), taints (7) |
| Container no GPU | Toolkit/containerd (4), operator (8) |
| No default StorageClass | Storage addon failed/skipped (8.3) |
| Ingress 404/no route | Ingress class/hosts, publish IP (8.2) |
| Broken after reboot | Step 12 reboot order |
| Project pod Forbidden/starved | quota ceiling/key (10A.3-4), RBAC (10A.2), pool label (10A.1/5) |
| User grabs all GPUs | missing quota/limits — apply 10A.3 + 10A.5 |

Automation (Ansible/scripts) comes after this guide is confirmed
end-to-end on the target cluster. Until then: text commands only.
