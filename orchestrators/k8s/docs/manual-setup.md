# Kubernetes (K8s) setup guide

Text-only, step-by-step manual guide. No scripts, no Ansible, no
automation in this phase. Follow the steps in order. Confirm each
expected result before moving on.

> **How to customize every step:** each step lists the default value
> or command, then a **Customize** note: what to change, where it
> lives, how to check it. Replace every `<placeholder>` with cluster
> values. MIG profile IDs, BDFs, node IPs, and secrets always come
> from your target cluster — never copy them from another machine.

Supported GPU = any NVIDIA GPU that supports MIG and PCIe
passthrough on your driver branch, running as a Kubernetes worker
node (bare-metal host, or a KVM guest built by the KVM guide). GPU
model is never assumed. This guide uses **kubeadm** (vanilla
upstream Kubernetes). For lightweight clusters use the K3s guide.

**Relation to KVM guide:** Kubernetes runs *on* hosts. If a node is
a KVM VM, complete the KVM guide first (driver Job A or B inside that
VM, MIG/VFIO assignment, NAT networking), then run this guide inside
it. Bare-metal nodes skip hypervisor steps, start at Step 1.

---

## 0. Record your plan first

| Item | Your value |
|---|---|
| OS + version (all nodes) | `<e.g. Ubuntu Server 24.04 LTS>` |
| Kubernetes version (pin one) | `<v1.xx.y>` |
| Control-plane node(s) | `<hostnames/IPs; HA count>` |
| Worker node(s) | `<hostnames/IPs>` |
| Pod CIDR | `<10.244.0.0/16 (Calico/Flannel default per CNI)>` |
| Service CIDR | `<10.96.0.0/12>` |
| API endpoint | `<https://<api-vip-or-dns>:6443>` |
| CNI plugin | `<Calico / Cilium / Flannel>` |
| Container runtime | `<containerd>` |
| GPU driver branch (GPU workers) | `<pinned server/open branch>` |
| GPU exposure mode | `<whole-GPU / MIG (Step 8)>` |
| Ingress + storage classes | `<ingress-nginx / custom; CSI/longhorn/etc>` |

GPU plan per worker:

| Node | GPU index | MIG on/off | MIG layout | Container GPU resource |
|---|---|---|---|---|
| `<worker>` | 0 | on | `<profile×n>` | `nvidia.com/mig-<profile>` |
| `<worker>` | 1 | off | none | `nvidia.com/gpu` |

Driver jobs (KVM guide Step 4.1 model):

- **Node:** pinned server driver, **open kernel modules**
  (`nvidia-driver-<branch>` + `nvidia-open-kernel-modules-<branch>`),
  headers/DKMS, `nvidia-fabricmanager-<branch>` on fabric GPUs,
  `nvidia-persistenced`. No auto-install. Container toolkit on node.
- **Pods:** no driver install in pods; devices handed over by
  GPU Operator/device plugin. CUDA ≤ node driver CUDA version.

Confirm: versions pinned, HA decision recorded, every GPU row
decided, CIDRs non-overlapping with LAN/NAT subnets (KVM NAT
subnets `192.168.122.0/24` etc. must not collide with pod/service CIDRs).

---

## 1. Operating system preparation

Famous supported server distros (same as KVM guide):

| Distro | Guidance |
|---|---|
| Ubuntu Server LTS | 24.04 LTS (22.04 LTS works) |
| Debian | 12 (bookworm) |
| RHEL / Rocky / AlmaLinux | 9.x |

Minimal server + OpenSSH per node. Unique hostname, admin user,
static IP/reservation, timezone, SSH keys. Update once, reboot:

```bash
cat /etc/os-release && hostname && ip -br addr
sudo apt update && sudo apt upgrade -y   # RHEL: sudo dnf update -y
sudo reboot
```

BIOS: VT-x/AMD-V always. IOMMU/VFIO only if node hosts VMs (usually
not for plain workers) or inside KVM guests (KVM guide handled it).

**Customize:** hostnames (kubeadm keys nodes by name), swap **off**
(required: `swapoff -a` + remove swap from `/etc/fstab`), time sync,
internal mirrors for apt/dnf **and** container image registries.

Confirm: unique reachable nodes, swap off (`free -h` shows 0 swap used path).

---

## 2. Host prerequisites (kernel, runtime prep)

On **every** node:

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
sysctl net.ipv4.ip_forward net.bridge.bridge-nf-call-iptables
```

Verify no swap; verify firewall ports per Step 9 later — at minimum
6443 (API, control plane), 10250 (kubelet), 2379/2380 (etcd, HA only).

**Customize:** sysctl values required by CNI choice; `THP` per Step 10.

Confirm: forwarding=1, modules loaded, swap off.

---

## 3. GPU drivers on GPU worker nodes — pinned server/open

Same rules as KVM guide 4.1–4.2. KVM-guest nodes already verified
Job B there — re-verify, don't reinstall blindly.

```bash
uname -r
mokutil --sb-state 2>/dev/null || true
lspci -Dnn | grep -i nvidia
lsmod | grep nouveau || echo "nouveau not loaded"
```

Blacklist `nouveau`, then pinned install (one branch, open modules,
no auto-install). Ubuntu/Debian names; RHEL per repo:

```bash
sudo tee /etc/modprobe.d/blacklist-nouveau.conf >/dev/null <<'EOF'
blacklist nouveau
options nouveau modeset=0
EOF
sudo update-initramfs -u
sudo apt update
sudo apt install -y linux-headers-$(uname -r) build-essential dkms
sudo apt install -y nvidia-driver-<branch> nvidia-open-kernel-modules-<branch>
sudo apt install -y nvidia-fabricmanager-<branch>   # fabric GPUs
sudo apt install -y nvidia-persistenced
apt-mark hold nvidia-driver-<branch> nvidia-open-kernel-modules-<branch> nvidia-fabricmanager-<branch>
```

Reboot; fabric before persistence; verify:

```bash
sudo systemctl start nvidia-fabricmanager nvidia-persistenced
nvidia-smi && nvidia-smi -L
dkms status | grep nvidia
```

Expected: all node GPUs listed, open flavor, pinned version.
Bare-metal MIG containers need no AI Enterprise license (license
applies only to KVM MIG-VF guests, KVM Job C).

**Customize:** `<branch>`, Secure Boot/MOK, Fabric Manager need, hold.

Confirm: `nvidia-smi` clean; branch/flavor in Step 0.

---

## 4. Container runtime (containerd)

Kubernetes needs CRI containerd **system-wide** (kubeadm does not
bundle a runtime):

```bash
sudo apt update
sudo apt install -y containerd
containerd --version
sudo systemctl enable --now containerd
```

Configure containerd for Kubernetes (systemd cgroup driver — must
match kubelet):

```bash
sudo mkdir -p /etc/containerd
containerd config default | sudo tee /etc/containerd/config.toml >/dev/null
sudo sed -i 's/SystemdCgroup = false/SystemdCgroup = true/' \
  /etc/containerd/config.toml
sudo systemctl restart containerd
```

GPU workers: also install NVIDIA Container Toolkit and configure
containerd (toolkit writes CDI/runtime config containerd reads):

```bash
# NVIDIA container-toolkit repo (Ubuntu/Debian pattern; RHEL dnf equivalent)
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | \
  sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
sudo apt update && sudo apt install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=containerd
sudo systemctl restart containerd
```

Confirm: `crictl info` (or `ctr version`) works, cgroup driver matches
kubelet plan, toolkit version recorded (Step 0 update).

**Customize:** containerd version pin, registry mirrors
(`/etc/containerd/certs.d/`, private registry auth), CDI mode
(GPU Operator may prefer CDI over runtime hooks — Step 8 decides),
`SystemdCgroup` must match kubelet `cgroupDriver` (Step 5 uses systemd).

---

## 5. Kubernetes packages (kubeadm, kubelet, kubectl)

Pin **one patch version** everywhere. Repos per distro (pkgs.k8s.io):
add the Kubernetes apt/dnf repo for that minor, then:

Ubuntu/Debian pattern:

```bash
sudo apt update
sudo apt install -y kubelet=<version>-<repo-rev> kubeadm=<version>-<repo-rev> kubectl=<version>-<repo-rev>
sudo apt-mark hold kubelet kubeadm kubectl
sudo systemctl enable --now kubelet
```

RHEL family: `dnf install -y kubelet-<version> kubeadm-<version> kubectl-<version>`
+ `dnf.hold` equivalent (`versionlock`) per repo docs.

Check exact package revision syntax in your distro repo
(`apt-cache madison kubeadm` / `dnf list kubeadm --showduplicates`)
— record the full pinned strings in Step 0.

**Customize:** version + repo revision, hold/lock policy,
`KUBELET_EXTRA_ARGS` (node-ip, cgroup driver) in
`/etc/sysconfig/kubelet` (RHEL) or systemd drop-in (Ubuntu).

Confirm: `kubeadm version`, `kubelet --version`, `kubectl version --client` agree.

---

## 6. Control plane init (kubeadm)

Choose CNI **before** init (pod CIDR must match CNI manifest).

Single control plane (lab/small):

```bash
sudo kubeadm init \
  --kubernetes-version <pinned-version> \
  --pod-network-cidr <pod-cidr> \
  --service-cidr <service-cidr> \
  --apiserver-advertise-address <control-plane-ip> \
  --control-plane-endpoint <api-endpoint-if-ha-or-lb>
mkdir -p ~/.kube && sudo cp /etc/kubernetes/admin.conf ~/.kube/config
sudo chown "$(id -u):$(id -g)" ~/.kube/config
kubectl get nodes
```

HA control plane (3 nodes): init first node with
`--control-plane-endpoint <shared-api-endpoint>` (VIP/LB/DNS — set up
before init), then `kubeadm join ... --control-plane` on nodes 2–3
with certificate key from first node. External LB/VIP itself is
host/network config (record in Step 0) — behind KVM NAT it must be
published through the KVM host (KVM guide 9.4 patterns).

Install CNI immediately after init (nodes stay NotReady without it):

```bash
kubectl apply -f <cni-manifest-for-your-plugin-and-pod-cidr>
kubectl get pods -n kube-system -w
kubectl get nodes
```

**Customize:** `--pod-network-cidr` must equal CNI manifest CIDR;
`--service-cidr`; apiserver advertise address (node IP clients reach);
feature gates/control-plane extra args only with recorded reason;
`--image-repository` mirror if registry access is proxied.

Confirm: control plane Ready, CNI pods Running, `kubectl cluster-info`.

Save join commands (worker + control-plane) securely — they contain
tokens/certs. Never commit them.

---

## 7. Join workers

On each worker (after Steps 1–5; GPU workers also 3 + MIG prep Step 8
order note below):

```bash
sudo kubeadm join <api-endpoint>:6443 --token <bootstrap-token> \
  --discovery-token-ca-cert-hash sha256:<hash>
kubectl get nodes -o wide   # from control plane
```

GPU ordering: driver (Step 3) before join; MIG instances can be
created before or after join, but **before** GPU Operator device
plugin registration (Step 8) or let operator MIG manager create them.

Label/taint mixed pools if needed:

```bash
kubectl label node <gpu-worker> gpu=true
kubectl taint nodes <gpu-worker> gpu=true:NoSchedule   # only if dedicated GPU pool
```

**Customize:** labels (zone/pool), taints (dedicated GPU pools),
node-ip if multi-homed (kubelet `--node-ip`).

Confirm: worker Ready, runtime healthy, no kubelet crashloop
(`journalctl -u kubelet`).

---

## 8. GPU Operator, MIG, and storage/ingress addons

### 8.1 GPU exposure (pick one owner — operator recommended)

Prereqs: Step 3 driver + Step 4 toolkit on GPU workers.

Manual MIG (if operator MIG manager not used):

```bash
sudo nvidia-smi -i <gpu-index> -mig 1
nvidia-smi mig -lgip -i <gpu-index> && nvidia-smi mig -lgipp -i <gpu-index>
sudo nvidia-smi mig -i <gpu-index> -cgi <profile-id>,... -C
nvidia-smi -L
# MIG-off GPU: nvidia-smi mig -i <n> -dgi; nvidia-smi -i <n> -mig 0
```

Operator install (Helm, pinned chart):

```bash
helm repo add nvidia https://helm.ngn.nvidia.com/nvidia && helm repo update
helm install gpu-operator nvidia/gpu-operator \
  --namespace gpu-operator --create-namespace \
  --version <chart-version> \
  --set driver.enabled=false \
  --set toolkit.enabled=true \
  --set devicePlugin.enabled=true \
  --set dcgm.enabled=true \
  --set migManager.enabled=true \
  --set mig.strategy=single
kubectl get pods -n gpu-operator -w
kubectl describe node <gpu-node> | grep -i nvidia
```

`driver.enabled=false`: node driver pinned manually (Step 3).
`mig.strategy=single` → pods use `nvidia.com/gpu: 1`;
`mixed` → `nvidia.com/mig-<profile>: 1` (operator MIG manager owns
layouts via ConfigMap — don't also run manual Step 5/8 MIG commands
on those nodes).

**Customize:** chart/app versions, toggles, MIG strategy/config,
CDI mode, tolerations restricting daemonsets to GPU nodes.

### 8.2 CNI already done (Step 6) — verify policy/DNS

CoreDNS Running; customize forwarders only via CNI/CoreDNS config
if LAN DNS must stay host-mediated (behind KVM NAT: KVM guide 6.6).

### 8.3 Ingress

Install one ingress controller (ingress-nginx or your choice) per
its Helm/manifest docs, pin version. Publish path: LAN → (host/KVM
host publish if node is KVM guest) → ingress → Service → Pod.
Customize: ingress class, TLS certs (cert-manager if used),
host/firewall ports (80/443 on publishing host only).

### 8.4 Storage

Default kubeadm has **no** provisioner. Install one CSI/local
solution (local-path, Longhorn, NFS-CSI, cloud CSI) per its docs,
pin version, set default StorageClass deliberately:

```bash
kubectl get storageclass
kubectl patch storageclass <chosen> -p '{"metadata": {"annotations":{"storageclass.kubernetes.io/is-default-class":"true"}}}'
```

**Customize:** provisioner type, node paths, replicas (Longhorn),
default class (exactly one).

Confirm: GPU resources match Step 0; ingress test host resolves via
planned publish path; PVC binds + writes.

---

## 9. Firewall ports between nodes

Allow only cluster-required flows (adjust to CNI + cloud docs):

| Port | From → To | Purpose |
|---|---|---|
| 6443/TCP | clients/workers → control plane | API |
| 2379–2380/TCP | control plane ↔ control plane | etcd (HA) |
| 10250/TCP | control plane → nodes | kubelet |
| 10259/TCP, 10257/TCP | control plane internal | scheduler/controller-manager (HA) |
| CNI ports (e.g. 8472/UDP Flannel, Calico/Cilium per docs) | node ↔ node | overlay policy |
| 80/443/TCP | LAN → publishing host/ingress only | workloads |

Ubuntu `ufw` / RHEL `firewalld` per node; behind KVM NAT, node↔node
traffic stays inside guest NAT networks — publish only API/ingress
host ports through KVM host (Step 8/9 of KVM guide), never etcd/kubelet.

**Customize:** source CIDRs (cluster/VPC only), CNI port set.

Confirm: nodes Ready after firewall enable; external only sees API/ingress as planned.

---

## 10. Test GPU workloads

Whole-GPU pod (MIG: swap resource to `nvidia.com/mig-<profile>`):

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
      resources: {limits: {"nvidia.com/gpu": 1}}
```

```bash
kubectl apply -f .gide-tmp/gpu-test.yaml
kubectl logs gpu-test && kubectl delete pod gpu-test
rm -rf .gide-tmp
```

Then your real workload with tolerations/nodeSelector as planned.
MIG pod must show only its MIG device in `nvidia-smi -L`.

**Customize:** image/CUDA tag, resource, tolerations.

Confirm: correct UUID/device, clean exit. Pending → Step 8
resources/tolerations; no device → Step 4 toolkit/operator.

---

## 11. Advanced configuration and best practices

- **Version lockstep:** kubeadm/kubectl/kubelet same minor; upgrade
  control plane → workers one minor at a time (kubeadm upgrade docs).
- **HA etcd/control plane** for production; regular etcd backups
  (`etcdctl snapshot save` per kubeadm docs) stored off-node, restore tested.
- **MIG lifecycle:** one owner (manual XOR migManager). Layout changes
  need drain + recreate + test pod.
- **Observability:** metrics-server, DCGM exporter via operator,
  log rotation (kubelet/containerd). Stop exporters during driver surgery.
- **Security:** RBAC least-privilege, bootstrap token expiry/rotation,
  cert renewal (`kubeadm certs renew`), image registry auth, Pod Security Standards.
- **Node tuning:** CPU manager, topology manager, hugepages for
  latency/GPU workloads — customize + test, record in Step 0.
- **Autoscaling/scheduling:** taints/labels for GPU pools (Step 7),
  priority classes for batch vs serving if mixed.

---

## 12. Managing the cluster (day-2 operations)

```bash
kubectl get nodes -o wide && kubectl top nodes
kubectl get pods -A -o wide
journalctl -u kubelet -f            # worker/control node
helm status gpu-operator -n gpu-operator
```

| Change | Method |
|---|---|
| Add worker | Steps 1–5 (+3) → join (7) → GPU verify (8/10) |
| Change MIG layout | Drain → recreate MIG (owner per Step 8) → test pod |
| Upgrade K8s | kubeadm upgrade path, cp/control plane first, then workers |
| Upgrade driver | Drain → pinned reinstall Step 3 → reboot node → test pod |
| Remove node | `kubectl drain --ignore-daemonsets` → `kubectl delete node` → `kubeadm reset` on host |
| Rotate certs/tokens | `kubeadm certs renew`, new bootstrap tokens per kubeadm docs |

---

## 13. Confirmation checklist

- [ ] Swap off, sysctl/modules ok, unique hostnames (Steps 1–2).
- [ ] GPU nodes: pinned server/open driver, Fabric Manager ok (3).
- [ ] containerd + toolkit config consistent (4); kube* versions pinned (5).
- [ ] Control plane + CNI Ready; join secrets stored outside repo (6–7).
- [ ] GPU resources match Step 0; MIG single owner; test pod passes (8, 10).
- [ ] Ingress + storage work via planned publish path (8); firewall scoped (9).
- [ ] etcd backup + upgrade path understood (11).

## 14. Reboot behavior

Node reboot order: driver (`nvidia-smi`) → MIG recreate (manual
owner) → kubelet/containerd autostart → GPU resources return →
test pod. KVM-guest nodes: KVM guide Step 14 first (VFIO binds),
then this list. Control-plane reboot: etcd/kube-apiserver via
systemd; verify `kubectl get nodes` Ready before workloads.

## 15. Troubleshooting

| Symptom | Check (step) |
|---|---|
| Node NotReady | CNI CIDR (6), sysctl (2), kubelet logs |
| Join fails (token/hash) | Fresh token/hash from control plane (7); time sync |
| Pod Pending GPU | Allocatable resource names (8), taints/tolerations (7) |
| Container no GPU | Toolkit/containerd (4), operator (8) |
| MIG profile missing | Strategy/layout owner (8) |
| API unreachable | SANs/endpoint, firewall 6443 (9), KVM publish if guest |
| Broken after reboot | Step 14 order |

Automation (Ansible/scripts) comes after this guide is confirmed
end-to-end on the target cluster. Until then: text commands only.
