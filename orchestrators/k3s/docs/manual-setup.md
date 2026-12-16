# K3s setup guide — single server

Text-only, step-by-step manual guide. No scripts, no Ansible, no
automation in this phase. Follow the steps in order. Confirm each
expected result before moving on.

> **Scope:** one physical (bare-metal) server runs **all** K3s
> components: control plane + worker (server+agent combined),
> embedded containerd, networking, storage, GPU workloads. No
> virtualization layer in this guide. A larger/multi-node
> deployment uses the Kubernetes guide instead.

> **How to customize every step:** each step lists the default value
> or command, then a **Customize** note: what to change, where it
> lives, how to check it. Replace every `<placeholder>` with host
> values. MIG profile IDs, BDFs, node IPs, and secrets always come
> from your target host — never copy them from another machine.

Supported GPU = any NVIDIA GPU that supports MIG on your driver
branch, installed directly in this server. GPU model is never assumed.

---

## 0. Record your plan first

| Item | Your value |
|---|---|
| OS + version | `<e.g. Ubuntu Server 24.04 LTS>` |
| Hostname (single node) | `<gpuhost01>` |
| Node IP (LAN, static or reserved) | `<host-ip>` |
| K3s version (pin one) | `<version>` |
| Node token location | `<secret store, never commit>` |
| API endpoint | `<https://<node-ip-or-dns>:6443>` |
| Pod/service CIDRs | `<10.42.0.0/16, 10.43.0.0/16 defaults>` |
| GPU driver branch | `<pinned server/open branch>` |
| GPU exposure mode | `<whole-GPU / MIG profiles>` |
| Components to keep/disable | `<traefik, servicelb, local-path — defaults>` |
| Storage | `<local-path default>` |

GPU plan (this single server) + **project allocation table in 10A.1**
(no user may exceed namespace quota):

| GPU index | MIG on/off | MIG layout (profiles × count) | Pod GPU resource |
|---|---|---|---|
| 0 | on | `<profile×n, ...>` | `nvidia.com/mig-<profile>` |
| 1 | on | `<profiles>` | `nvidia.com/mig-<profile>` |
| 2 | off | none | `nvidia.com/gpu` |
| 3 | off | none | `nvidia.com/gpu` |

Driver jobs — install on **this host only** (pods install nothing):

- **Host/node:** pinned server driver, **open kernel modules**
  (`nvidia-driver-<branch>-open` open driver meta-package),
  headers/DKMS, `nvidia-fabricmanager-<branch>` on fabric GPUs,
  `nvidia-persistenced`. No auto-install. Container toolkit on host.
- **Pods:** receive already-driven devices via GPU Operator/device
  plugin. CUDA toolkit version ≤ node driver CUDA version.

Confirm: version pinned, every GPU row decided, API endpoint uses
the host LAN IP/DNS directly (no publishing layer needed).

---

## 1. Operating system preparation

Famous supported server distros:

| Distro | Guidance |
|---|---|
| Ubuntu Server LTS | 24.04 LTS (22.04 LTS works) |
| Debian | 12 (bookworm) |
| RHEL / Rocky / AlmaLinux | 9.x |

Install minimal server + OpenSSH on bare metal. Set hostname, admin
user, static LAN IP or DHCP reservation, timezone, SSH keys
(`~/.ssh/authorized_keys`, 600/700). Update once, reboot:

```bash
cat /etc/os-release && hostname && ip -br addr
sudo apt update && sudo apt upgrade -y   # RHEL: sudo dnf update -y
sudo reboot
```

BIOS: enable virtualization extensions only if you later run VMs on
this host (not part of this guide). Kernel IOMMU parameters are
**not** required for bare-metal K3s GPU containers.

**Customize:** hostname, static IP vs reservation, swap off
(`swapoff -a`, remove from `/etc/fstab`), time sync, internal mirrors.

Confirm: host boots, SSH reachable on LAN IP, unique hostname.

---

## 2. Host prerequisites (kernel, sysctl)

```bash
echo -e "overlay\nbr_netfilter" | sudo tee /etc/modules-load.d/k3s.conf
sudo modprobe overlay br_netfilter

cat <<'EOF' | sudo tee /etc/sysctl.d/99-k3s.conf
net.bridge.bridge-nf-call-iptables  = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.ipv4.ip_forward                 = 1
EOF
sudo sysctl --system
sysctl net.ipv4.ip_forward net.bridge.bridge-nf-call-iptables
```

Host networking is direct: node IP on the LAN NIC, default route via
site gateway (OS installer Step 1). K3s CNI (flannel default) routes
pod traffic stays inside this single node. Firewall: Step 9.

**Customize:** sysctl values required by CNI; time source; journald sizing.

Confirm: forwarding=1, modules loaded, `ip route` via LAN gateway.

---

## 3. GPU drivers — pinned server/open (host only)

Pre-checks:

```bash
uname -r
mokutil --sb-state 2>/dev/null || true
lspci -Dnn | grep -i nvidia
lsmod | grep nouveau || echo "nouveau not loaded"
dpkg -l | grep -E "nvidia|fabricmanager" || echo "no nvidia packages yet"
```

**Official NVIDIA repositories (use these — pin branch/version, verify signatures):**

| Component | Official source |
|---|---|
| Server driver + open modules | NVIDIA datacenter driver repo for your distro (`developer.download.nvidia.com/compute/cuda/repos/<distro>/x86_64/` CUDA repo family) **or** distro vendor packages pinned to `<branch>`; follow NVIDIA datacenter-driver install docs for repo registration + GPG key |
| Container toolkit | `https://nvidia.github.io/libnvidia-container/<distro>/nvidia-container-toolkit.list` + key `https://nvidia.github.io/libnvidia-container/gpgkey` |
| GPU Operator (Helm) | `helm repo add nvidia https://helm.ngn.nvidia.com/nvidia` |
| vGPU guest driver (KVM guests only) | NVIDIA AI Enterprise portal (licensed download) |

Register the driver repo signed, per NVIDIA docs for your distro, e.g. Ubuntu pattern (adapt distro/version; keys rotate — take current values from NVIDIA docs page, never copy old keys):

```bash
# NVIDIA CUDA/driver repo (official): replace <distro> (ubuntu2404/ubuntu2204/debian12/…) per NVIDIA docs
curl -fsSL https://developer.download.nvidia.com/compute/cuda/repos/<distro>/x86_64/cuda-keyring_1.1-1_all.deb -o /workspace/orchestrators/k3s/tmp/cuda-keyring.deb
sudo dpkg -i /workspace/orchestrators/k3s/tmp/cuda-keyring.deb
sudo apt update
# then install pinned same-branch packages below; verify: apt-cache policy nvidia-driver-<branch>
```

RHEL family: NVIDIA repo via `dnf config-manager --add-repo` with the official `.repo` URL from NVIDIA docs + `rpm --import` of NVIDIA GPG key, then same pinned packages (`dnf install nvidia-driver-<branch> …` per-repo names). Record repo name + branch in Step 0. **Never** add third-party driver repos (RPMFusion/PPA auto picks) for Job A/B server installs.

Blacklist `nouveau`, purge wrong/mixed sets if present, then pinned
install from the official repo above (Ubuntu/Debian names; RHEL dnf
equivalents — no auto-install, no third-party repos):

```bash
sudo tee /etc/modprobe.d/blacklist-nouveau.conf >/dev/null <<'EOF'
blacklist nouveau
options nouveau modeset=0
EOF
sudo update-initramfs -u
sudo apt update
sudo apt install -y linux-headers-$(uname -r) build-essential dkms
sudo apt install -y nvidia-driver-<branch>-open   # official NVIDIA repo, pinned branch (open meta-package; do not mix with proprietary nvidia-driver-<branch>)
sudo apt install -y nvidia-fabricmanager-<branch>   # fabric GPUs
sudo apt install -y nvidia-persistenced
sudo systemctl enable nvidia-persistenced nvidia-fabricmanager 2>/dev/null || true
apt-mark hold nvidia-driver-<branch>-open nvidia-fabricmanager-<branch>
```

Secure Boot: enroll MOK key per distro docs if module load fails;
never proceed with mixed modules. Reboot, fabric before persistence:

```bash
sudo systemctl start nvidia-fabricmanager nvidia-persistenced
nvidia-smi && nvidia-smi -L
dkms status | grep nvidia
```

Expected: every GPU listed, open flavor, pinned version.
Bare-metal MIG containers need **no** AI Enterprise license.

**Customize:** `<branch>`, Secure Boot policy, Fabric Manager need, hold.

Confirm: `nvidia-smi` clean; branch/flavor recorded in Step 0.

---

## 4. Container toolkit (bundled containerd)

K3s bundles containerd — no separate runtime install. GPU pods need
the NVIDIA Container Toolkit configured into K3s containerd.

```bash
distribution=$(. /etc/os-release; echo $ID)$VERSION_ID
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/nvidia-container-toolkit.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt update
sudo apt install -y nvidia-container-toolkit
```

Order: install K3s first (Step 6), then
`sudo nvidia-ctk runtime configure --runtime=containerd` against K3s
containerd config, merge snippet it prints, restart `k3s` service.
Record the edited config path for your K3s version.

**Customize:** toolkit version pin, configure-before/after-install
order per K3s docs, CDI vs runtime-hook mode (Step 7 decides).

Confirm: toolkit version recorded; config step planned for Step 6.2.

---

## 5. MIG preparation on this server

Per GPU: MIG on + instances, or MIG off. Stop GPU workloads first.

```bash
# MIG-on:
sudo nvidia-smi -i <gpu-index> -mig 1
nvidia-smi mig -lgip -i <gpu-index>    # profile IDs (host-authoritative)
nvidia-smi mig -lgipp -i <gpu-index>   # valid placements
sudo nvidia-smi mig -i <gpu-index> -cgi <profile-id>,<profile-id>,... -C
nvidia-smi -L

# MIG-off:
sudo nvidia-smi mig -i <gpu-index> -dgi 2>/dev/null || true
sudo nvidia-smi -i <gpu-index> -mig 0
nvidia-smi -q -i <gpu-index> | grep -A2 "MIG Mode"   # Disabled
```

Record per Step 0. MIG is not persistent across reboot: recreate in
Step 12 order, or let GPU Operator MIG manager own it (Step 7).
Pick **one** owner — manual XOR operator — never both.

**Customize:** on/off split, profile mix/count (only `-lgipp` placements).

Confirm: `nvidia-smi -L` matches Step 0.

---

## 6. Install K3s — all components on this single server

### 6.1 Server install (control plane + worker combined)

```bash
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION=<pinned-version> sh -s - server \
  --tls-san <node-ip-or-dns> \
  --node-name <hostname>
sudo k3s kubectl get nodes
sudo cat /var/lib/rancher/k3s/server/node-token   # copy NOW to /workspace/orchestrators/k3s/configs/ (chmod 600), never commit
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

### 6.2 Container toolkit merge + restart

```bash
sudo nvidia-ctk runtime configure --runtime=containerd   # merge snippet into K3s containerd config
sudo systemctl restart k3s
sudo k3s kubectl get nodes,pods -A
```

### 6.3 Access

```bash
mkdir -p /workspace/orchestrators/k3s/configs/kubeconfig
cp /etc/rancher/k3s/k3s.yaml /workspace/orchestrators/k3s/configs/kubeconfig/k3s.yaml
chmod 600 /workspace/orchestrators/k3s/configs/kubeconfig/k3s.yaml
export KUBECONFIG=/workspace/orchestrators/k3s/configs/kubeconfig/k3s.yaml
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
  -f /workspace/orchestrators/k3s/helm-values/gpu-operator.yaml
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

## 8. Workloads, ingress, storage, networking

Single-node defaults already installed (6.1): traefik ingress,
ServiceLB, local-path. Customize explicitly:

- **Ingress:** keep traefik or `--disable traefik` + own ingress.
  Hosts/TLS per Ingress objects; LAN clients reach node IP:80/443.
- **ServiceLB:** publishes LoadBalancer IPs from node — customize
  IP range to free LAN addresses, or disable + use NodePort/Ingress only.
- **Storage:** `local-path` default class (`/var/lib/rancher/k3s/storage`).
  Customize `storageClassName` (Longhorn/NFS) if persistence needs it.
- **Pod networking:** flannel pod CIDR on this node; hostNetwork pods
  share LAN IP (use sparingly, record why).
- **GPU scheduling/isolation:** single node holds all GPUs —
  per-project isolation is namespace quota + RBAC + MIG profiles
  (Step 10A). Taints do not help single-node; quotas do.

Verify: plain nginx pod via ingress, PVC binds on local-path,
GPU test pod (Step 9) schedules on this node.

---

## 9. Firewall (single host, LAN-facing)

Default K3s opens what it needs locally. Enforce LAN policy:

```bash
sudo ufw allow 6443/tcp comment 'k3s api'
sudo ufw allow 80,443/tcp comment 'ingress'
sudo ufw allow from <admin-subnet> to any port 22 proto tcp
sudo ufw enable && sudo ufw status numbered
```

RHEL: firewalld equivalents. Never expose etcd (2379/2380, embedded
mode) or kubelet (10250) beyond localhost/LAN admin need.
CNI ports matter node↔node only — single node needs none externally
unless you later add agents (then follow K3s networking docs).

**Customize:** API source CIDRs, ingress HTTP/HTTPS, SSH scope.

Confirm: API/ingress reachable as planned; etcd/kubelet not LAN-open.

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
kubectl apply -f /workspace/orchestrators/k3s/manifests/gpu-test.yaml
kubectl logs gpu-test
kubectl delete pod gpu-test
```

Then your real workload. MIG pod shows only its MIG device.

**Customize:** image/CUDA tag, resource name/count per Step 0.

Confirm: correct UUID/profile, clean exit. Pending → Step 7
resources; no device → Step 4/7 toolkit; driver error → Step 3.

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
preemption/queueing (Step 11). Quota is the hard ceiling, not a scheduler.

### 10A.1 Design the allocation table (Step 0 extension)

Record per project BEFORE creating anything:

| Project (namespace) | Owner/group | Whole-GPU quota | MIG profile quota | Node pool |
|---|---|---|---|---|
| `<team-a>` | `<group-a>` | `<n>` | `<profile>: <n>` | `<all / labeled nodes>` |
| `<team-b>` | `<group-b>` | `<n>` | none | `<all>` |

Sum of quotas per resource must be **≤ allocatable** on target
nodes (with headroom). Example single server, 8 GPUs MIG-off:
team-a=3, team-b=3, admin reserve=2 (unallocated = nobody can take
it — quota sums below capacity on purpose for headroom).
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
Operator/GPU config stays admin-only (Step 11/12 day-2).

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
cp /workspace/orchestrators/k3s/manifests/gpu-quota.example.yaml /workspace/orchestrators/k3s/tmp/gpu-quota-<team-a>.yaml
# edit namespace + numbers in tmp copy, then:
kubectl apply -f /workspace/orchestrators/k3s/tmp/gpu-quota-<team-a>.yaml
kubectl describe quota -n <team-a>
rm /workspace/orchestrators/k3s/tmp/gpu-quota-<team-a>.yaml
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

| Need | Strategy (Step 7/8) | Quota keys |
|---|---|---|
| Simple count split, whole GPUs | single / MIG-off | `nvidia.com/gpu` |
| Per-project slices, mixed sizes | `mixed` + migManager layouts per project | `nvidia.com/mig-<profile>` per profile |
| One profile for everyone | `single` with that profile | `nvidia.com/gpu` (plugin renames) |

Mixed layouts are owned by migManager ConfigMap: changing a
project's slice size = drain its pods → edit layout → recreate
instances → test pod (Step 10). Manual layouts and migManager
must not both own the same GPU.

### 10A.5 Pod rules users must follow (publish as project template)

```yaml
resources:
  limits: {nvidia.com/gpu: 1}       # exactly the slice granted; =requests
  requests: {nvidia.com/gpu: 1}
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

- **Pin everything:** K3s, operator, toolkit, driver branch.
  Upgrade as a compatible set (matrix check before each bump).
- **MIG lifecycle:** one owner (Step 5/7). Layout changes: drain
  GPU pods → recreate → test pod.
- **Backups:** K3s etcd snapshots (`k3s etcd-snapshot`, scheduled
  per K3s docs; SQLite default has no etcd snapshotting — choose
  `--cluster-init` embedded etcd if snapshots matter). Store off-host.
- **Single-node risks:** no HA — host failure = cluster down.
  Record accepted risk; test restore on spare host if uptime matters.
- **Observability:** DCGM exporter (operator) + Prometheus optional;
  stop exporters during driver/MIG surgery (they hold GPU handles).
- **Security:** kubeconfig = root-equivalent (protect copies),
  RBAC per namespace, firewall Step 9, image registry auth if needed.
- **Node tuning:** hugepages/NUMA only with measured need; record changes.

---

## 12. Managing the single server (day-2)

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

## 13. Confirmation checklist

- [ ] Single node Ready with control-plane + worker roles (6.1).
- [ ] Pinned server/open driver; Fabric Manager ok (3). Toolkit merged (6.2).
- [ ] MIG layouts match Step 0; one owner (5/7). Test pod passes (10).
- [ ] Project isolation: quota Forbidden at ceiling, cross-namespace
      RBAC denied, PSS restricted (10A).
- [ ] Firewall: API/ingress as planned; etcd/kubelet LAN-closed (9).
- [ ] Backups/snapshots configured off-host (11).

## 14. Troubleshooting

| Symptom | Check (step) |
|---|---|
| Node NotReady | `journalctl -u k3s`, flannel/CoreDNS (6) |
| Pod Pending (GPU) | Allocatable names/counts (7) |
| Container sees no GPU | Toolkit merge + restart (4, 6.2), operator (7) |
| MIG profile missing | Strategy + layout owner (5, 7) |
| API unreachable | TLS SANs (6.1), firewall 6443 (9), LAN IP (1) |
| Broken after reboot | Step 12 reboot order |
| Project pod Forbidden/GPU starved | quota at ceiling (10A.3), MIG key mismatch (10A.4), RBAC (10A.2) |
| User grabs all GPUs | missing quota/limits — apply 10A.3 + 10A.5 |

Automation (Ansible/scripts) comes after this guide is confirmed
end-to-end on the target server. Until then: text commands only.
