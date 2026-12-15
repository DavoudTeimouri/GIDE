# K3s setup guide

Text-only, step-by-step manual guide. No scripts, no Ansible, no
automation in this phase. Follow the steps in order. Confirm each
expected result before moving on.

> **How to customize every step:** each step lists the default value
> or command, then a **Customize** note: what to change, where it
> lives, how to check it. Replace every `<placeholder>` with host
> values. MIG profile IDs, BDFs, node IPs, and secrets always come
> from your target cluster — never copy them from another machine.

Supported GPU = any NVIDIA GPU that supports MIG and PCIe
passthrough on your driver branch, running as a K3s worker node
(bare-metal host, or a KVM guest built by the KVM guide). GPU model
is never assumed.

**Relation to KVM guide:** K3s runs *on* a host. If the host is a
KVM VM, complete the KVM guide first (driver Job A or B inside that
VM, MIG/VFIO assignment, NAT networking), then run this guide inside
it. Bare-metal hosts skip the hypervisor steps and start at Step 1.

---

## 0. Record your plan first

| Item | Your value |
|---|---|
| OS + version (control + workers) | `<e.g. Ubuntu Server 24.04 LTS>` |
| K3s version (pin one) | `<version>` |
| Control-plane node(s) | `<hostnames/IPs>` |
| Worker node(s) | `<hostnames/IPs>` |
| Cluster token location | `<secret store, never commit>` |
| API endpoint (VIP/LB or node IP) | `<https://<api>:6443>` |
| Pod/service CIDRs | `<10.42.0.0/16, 10.43.0.0/16 defaults>` |
| GPU driver branch (all GPU nodes) | `<pinned server/open branch>` |
| Container runtime | `<containerd (K3s bundled)>` |
| GPU exposure mode | `<whole-GPU / MIG profiles (below)>` |
| Storage class | `<local-path default / custom>` |

GPU plan per worker (adapt KVM Step 0 idea to containers):

| Node | GPU index | MIG on/off | MIG layout | Container GPU resource |
|---|---|---|---|---|
| `<worker>` | 0 | on | `<profile×n>` | `nvidia.com/mig-<profile>` |
| `<worker>` | 1 | off | none | `nvidia.com/gpu` |

Driver jobs (same model as KVM guide Step 4.1):

- **Host/node:** pinned server driver, **open kernel modules**
  (`nvidia-driver-<branch>` + `nvidia-open-kernel-modules-<branch>`),
  headers/DKMS, `nvidia-fabricmanager-<branch>` on fabric GPUs,
  `nvidia-persistenced`. No auto-install. Container toolkit on node.
- **Pods:** no driver install in pods. Pods receive already-driven
  devices via GPU Operator / device plugin. CUDA toolkit version
  ≤ node driver CUDA version (read from `nvidia-smi`).

Confirm: versions pinned, every GPU row decided (on/off + layout),
token + API endpoint recorded (token stored outside repo).

---

## 1. Operating system preparation

Famous supported server distros (same guidance as KVM guide):

| Distro | Guidance |
|---|---|
| Ubuntu Server LTS | 24.04 LTS (22.04 LTS works) |
| Debian | 12 (bookworm) |
| RHEL / Rocky / AlmaLinux | 9.x |

Install minimal server + OpenSSH per node. Set hostname, admin user,
static IP or DHCP reservation, timezone, SSH keys
(`~/.ssh/authorized_keys`, 600/700). Update once, reboot:

```bash
cat /etc/os-release && hostname && ip -br addr
sudo apt update && sudo apt upgrade -y   # RHEL: sudo dnf update -y
sudo reboot
```

Kernel/BIOS (bare-metal GPU nodes): enable VT-x/AMD-V, IOMMU only if
the node will itself host VMs (usually **not** for plain K3s workers —
skip KVM IOMMU/VFIO unless nested virtualization is intended).
Inside a KVM guest, IOMMU/VFIO were handled by the KVM guide.

**Customize:** hostname per node (unique — K3s keys nodes by it),
swap off (K3s tolerates swap in recent versions but memory accounting
docs recommend off: `swapoff -a`, remove from `/etc/fstab`),
firewall baseline (Step 8), internal apt/dnf mirror.

Confirm: every node boots, reachable by SSH, unique hostnames.

---

## 2. Host prerequisites (kernel, networking, sysctl)

On **every** node:

```bash
# Load overlay/br_netfilter (CNI needs them)
echo -e "overlay\nbr_netfilter" | sudo tee /etc/modules-load.d/k3s.conf
sudo modprobe overlay br_netfilter

# Sysctl for container networking
cat <<'EOF' | sudo tee /etc/sysctl.d/99-k3s.conf
net.bridge.bridge-nf-call-iptables  = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.ipv4.ip_forward                 = 1
EOF
sudo sysctl --system
sysctl net.ipv4.ip_forward net.bridge.bridge-nf-call-iptables
```

Optional but recommended: disable swap persistently, set time sync
(`chrony`/`systemd-timesyncd`), raise `fs.inotify.max_user_watches`
only if workloads need it.

**Customize:** modules/sysctl values are not optional for CNI;
time source; journald/logrotate sizing (Step 8).

If node is a KVM guest behind host NAT (KVM guide Step 9): guest IP
is NAT-internal. Server/worker reachability still works node-to-node
inside the cluster networks — but **control-plane API published to
LAN must go through the KVM host** (DNAT/proxy, KVM guide 9.4).
Record API endpoint accordingly (Step 0). Never bridge a K3s node NIC.

Confirm: forwarding=1, modules loaded, `ip route` sane.

---

## 3. GPU drivers on GPU worker nodes — pinned server/open

Repeats KVM guide 4.1–4.2 for bare-metal/container-host nodes.
Inside a KVM guest, the guest already has Job B server/open driver
from KVM Step 12 — verify it here instead of reinstalling.

Pre-checks + `nouveau` blacklist (same as KVM 4.2):

```bash
uname -r
mokutil --sb-state 2>/dev/null || true
lspci -Dnn | grep -i nvidia
lsmod | grep nouveau || echo "nouveau not loaded"
```

Pinned install (Ubuntu/Debian names; RHEL equivalents per repo —
no auto-install, one branch, open modules):

```bash
sudo apt update
sudo apt install -y linux-headers-$(uname -r) build-essential dkms
sudo apt install -y nvidia-driver-<branch> nvidia-open-kernel-modules-<branch>
sudo apt install -y nvidia-fabricmanager-<branch>   # fabric GPUs
sudo apt install -y nvidia-persistenced
sudo systemctl enable nvidia-persistenced nvidia-fabricmanager 2>/dev/null || true
apt-mark hold nvidia-driver-<branch> nvidia-open-kernel-modules-<branch> nvidia-fabricmanager-<branch>
```

Reboot, start fabric before persistence, verify:

```bash
sudo systemctl start nvidia-fabricmanager
sudo systemctl start nvidia-persistenced
nvidia-smi && nvidia-smi -L
dkms status | grep nvidia
```

Expected: all GPUs of that node listed, open flavor, pinned version.

**Customize:** `<branch>`, Secure Boot/MOK policy, Fabric Manager
required vs not (topology), hold policy. MIG note: creating MIG
instances on the **node/kernel** (Step 5) uses this host driver —
for bare-metal nodes there is no vGPU guest, so no AI Enterprise
license is needed for MIG containers. (License applies only to
KVM MIG-VF guests, KVM guide Job C.)

Confirm: `nvidia-smi` clean; branch + flavor recorded in Step 0.

---

## 4. Container runtime + NVIDIA Container Toolkit

K3s bundles containerd. GPU containers need the NVIDIA Container
Toolkit so containerd hands devices to pods.

```bash
# NVIDIA container toolkit repo + packages (Ubuntu/Debian pattern;
# RHEL: dnf equivalents from NVIDIA container-toolkit repo docs)
distribution=$(. /etc/os-release; echo $ID)$VERSION_ID
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/nvidia-container-toolkit.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt update
sudo apt install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=containerd
```

K3s manages its own containerd config — after installing K3s
(Step 5), re-run the configure step against K3s containerd or merge
the generated `config.toml` snippet it prints, then restart K3s.
Record which config path you edited.

Smoke test (standalone containerd path may differ under K3s; the
device-plugin test in Step 6 is authoritative):

```bash
nvidia-ctk runtime configure --runtime=containerd --help
```

**Customize:** toolkit version (pin it), containerd config path
(K3s: `/var/lib/rancher/k3s/agent/etc/containerd/config.toml` area —
follow K3s container-runtime docs for your version), CDI vs
nvidia-ctk runtime mode per GPU Operator docs (Step 6).

Confirm: toolkit package version recorded; config snippet location recorded.

---

## 5. MIG preparation on GPU workers

Per physical GPU: MIG on + instances, or MIG off (whole GPU).
Same commands as KVM guide Step 11B/11A, now on the node itself.

No GPU process may own the GPU during toggles (stop GPU pods first).

```bash
# MIG-on GPU:
sudo nvidia-smi -i <gpu-index> -mig 1
nvidia-smi -q -i <gpu-index> | grep -A2 "MIG Mode"    # Enabled
nvidia-smi mig -lgip -i <gpu-index>                   # profile IDs (host-authoritative)
nvidia-smi mig -lgipp -i <gpu-index>                  # valid placements
sudo nvidia-smi mig -i <gpu-index> -cgi <profile-id>,<profile-id>,... -C
nvidia-smi -L                                          # MIG devices listed

# MIG-off GPU:
sudo nvidia-smi mig -i <gpu-index> -dgi 2>/dev/null || true
sudo nvidia-smi -i <gpu-index> -mig 0
nvidia-smi -q -i <gpu-index> | grep -A2 "MIG Mode"    # Disabled
```

Record layout per Step 0. MIG does not persist across node reboot —
recreate after reboot (Step 13) or use GPU Operator MIG manager
(Step 6) which recreates on node start. Pick **one** owner:
manual `nvidia-smi` XOR operator MIG manager, never both fighting.

**Customize:** on/off split, profile mix/count (only `-lgipp`
placements), recreate-on-boot owner.

Confirm: `nvidia-smi -L` matches Step 0 layout for every GPU.

---

## 6. Install K3s cluster

### 6.1 Control-plane (server) node

Pin the version. Install command pattern (adjust flags to your plan):

```bash
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION=<pinned-version> sh -s - server \
  --cluster-init \
  --tls-san <api-ip-or-dns> \
  --node-name <server-hostname>
sudo k3s kubectl get nodes
sudo cat /var/lib/rancher/k3s/server/node-token   # store outside repo NOW
```

For HA control plane (3 servers): repeat with `--server https://<existing-server>:6443`
+ token per K3s HA docs instead of `--cluster-init` on joiners.
Single-server clusters: `--cluster-init` is unnecessary; omit it.

**Customize:** version pin, `--tls-san` (every IP/DNS clients use),
embedded etcd vs external DB, `--node-ip`, `--disable` components
(traefik/servicelb if you bring your own ingress/LB), datastore args.
Record final flags in Step 0 docs (no secrets).

### 6.2 Worker nodes (incl. GPU workers)

```bash
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION=<same-pinned-version> sh -s - agent \
  --server https://<api-endpoint>:6443 \
  --token <node-token> \
  --node-name <worker-hostname>
sudo k3s kubectl get nodes -o wide
```

GPU workers: install/verify Steps 3–5 **before** joining, so the
device plugin (Step 7) sees clean devices on first registration.

### 6.3 Access

```bash
sudo k3s kubectl get nodes,pods -A
cp /etc/rancher/k3s/k3s.yaml ~/.kube/config   # or KUBECONFIG=…
kubectl get nodes
```

Server runs as systemd `k3s` service (`systemctl status k3s`);
agents as `k3s-agent`. Logs: `journalctl -u k3s -f`.

Confirm: all nodes `Ready`, system pods running, no CrashLoop from
CNI/DNS. Fix networking (Step 2) before GPU work if nodes flap.

---

## 7. GPU Operator / device plugin + MIG in Kubernetes

**Choose one exposure path; do not run two pluginspaints:**
(a) NVIDIA GPU Operator (recommended: driver-agnostic toolkit,
device plugin, DCGM, MIG manager), or (b) standalone device plugin
+ manual MIG (Step 5). Below is the operator pattern.

Prereqs on GPU workers: Steps 3–5 done, toolkit config merged (Step 4).

Install operator (Helm; pin chart/app versions together):

```bash
helm repo add nvidia https://helm.ngn.nvidia.com/nvidia
helm repo update
helm install gpu-operator nvidia/gpu-operator \
  --namespace gpu-operator --create-namespace \
  --version <chart-version> \
  --set driver.enabled=false \
  --set toolkit.enabled=true \
  --set devicePlugin.enabled=true \
  --set dcgm.enabled=true \
  --set migManager.enabled=true \
  --set mig.strategy=single   # or mixed; see Customize
kubectl get pods -n gpu-operator -w
nvidia-smi -L   # on each GPU node (via node shell / debug pod)
kubectl describe node <gpu-node> | grep -i nvidia
```

`driver.enabled=false` because the node driver is pinned manually
(Step 3) — enabling operator driver management would replace it.
Only flip to `true` if you deliberately migrate driver ownership
to the operator (then redo Step 3 verification against its branch).

MIG strategies:

- `single`: every MIG GPU exposes one profile as `nvidia.com/gpu`
  (pods request `nvidia.com/gpu: 1`). Simplest; one layout per node pool.
- `mixed`: profiles exposed as `nvidia.com/mig-<profile>` resources.
  Pods must request the exact profile resource. MIG manager
  (`mig.config` ConfigMap) owns layouts — set layouts there, not
  with manual Step 5 commands on those nodes.

Whole-GPU pods: request `nvidia.com/gpu: 1` on MIG-off GPUs
(single strategy) — verify node allocatable counts.

DaemonSet/toolkit note: after operator install, confirm on each GPU
node `nvidia-ctk` runtime hooks are effective (test pod Step 8 is proof).

**Customize:** operator chart + app versions, `driver.enabled`,
component toggles (dcgm/migManager/gfd), `mig.strategy`,
`mig.config`/devicePlugin config, tolerations/labels so only GPU
nodes schedule operator daemonsets.

Confirm: operator pods Running, node shows `nvidia.com/gpu` and/or
`nvidia.com/mig-*` allocatable matching Step 0, no driver churn.

---

## 8. Workload access, storage, and networking basics

Control-plane access (Step 6.3) is admin path. For workloads:

- **Ingress:** K3s bundled traefik (unless disabled in 6.1). Expose
  services via Ingress; publish node/host ports only via host/KVM
  NAT rules behind firewalls — never open node ports to LAN by default.
- **ServiceLB / NodePort:** customize ports; behind KVM NAT these
  publish through the KVM host (KVM guide 9.4), not directly.
- **Storage:** default `local-path` provisioner suits single-node/
  edge. Customize: `storageClassName` per PVC (longhorn/nfs/csi),
  `local-path` node path (`/var/lib/rancher/k3s/storage`).
- **Firewall between nodes:** allow K3s ports node↔node
  (6443 API, 2379-2380 etcd HA, 10250 kubelet, 8472/UDP flannel
  default CNI — verify against your K3s version docs). UFW/firewalld
  per node; single-node clusters still lock down WAN side.
- **GPU scheduling:** taint/label GPU nodes if mixed pools exist:
  `kubectl taint nodes <node> gpu=true:NoSchedule` + pod tolerations.
  Customize: nodeSelector/tolerations per workload class.

Verify: samplehost-only-nginx (no GPU) + GPU test pod (Step 9) both
schedule correctly; `kubectl get svc,ingress -A` matches plan.

---

## 9. Test GPU workloads

Minimal GPU sanity pod (whole-GPU resource; for MIG use the
profile resource from Step 7):

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: gpu-test
spec:
  restartPolicy: Never
  containers:
    - name: cuda
      image: <cuda-sample-image>   # CUDA version ≤ node driver CUDA
      command: ["nvidia-smi"]
      resources:
        limits:
          nvidia.com/gpu: 1        # or nvidia.com/mig-<profile>: 1
```

```bash
kubectl apply -f .gide-tmp/gpu-test.yaml   # inside repo, delete after
kubectl logs gpu-test
kubectl delete pod gpu-test
rm -rf .gide-tmp
```

Then a realistic workload (your inference/training image) with the
right resource + tolerations. MIG pod `nvidia-smi -L` must show
only its MIG device.

**Customize:** image + CUDA tag, resource name/count per Step 0,
tolerations for tainted GPU nodes, runtimeClass if CDI mode needs it.

Confirm: test pod completes, shows correct GPU/MIG UUID, exits
cleanly. Failure ladder: pod Pending → node resources (Step 7);
container no device → toolkit/runtime (Step 4/7); driver mismatch
→ Step 3 branch/CUDA.

---

## 10. Advanced configuration and best practices

- **Version discipline:** pin K3s, operator, toolkit, driver branch.
  Upgrade driver/toolkit/operator as a set; read compatibility matrix.
- **MIG lifecycle:** one owner (Step 5). Document layout per node in
  Step 0; changes need pod drain (`kubectl drain`) + MIG recreate.
- **Observability:** DCGM exporter (operator) → Prometheus; keep
  exporter off nodes during manual driver/MIG surgery (it holds handles).
- **Node tuning:** CPU manager policy, hugepages for latency workloads,
  NUMA awareness for fabric GPUs — customize via kubelet config /
  operator values, test with test pods.
- **Security:** restrict API (firewall/VIP/LB, cert SANs), RBAC per
  namespace, image pulling via private registry if required,
  `securityContext` drop caps in workload templates.
- **Backups:** etcd snapshots (`k3s etcd-snapshot`, cron per K3s docs)
  + workload manifests stored outside repo if site-specific.
  Customize retention/location (off-node) and restore test.
- **Upgrades:** control plane first, then workers, one minor at a
  time per K3s upgrade docs; drain GPU nodes before kernel/driver work.

---

## 11. Managing the cluster (day-2 operations)

```bash
kubectl get nodes -o wide
kubectl top nodes
kubectl get pods -A -o wide
systemctl status k3s k3s-agent        # on respective nodes
journalctl -u k3s -f
kubectl describe node <gpu-node> | grep -A8 Allocatable
helm status gpu-operator -n gpu-operator
```

Change patterns (manual, confirm each):

| Change | Method |
|---|---|
| Add worker | Steps 1–5 on new node → join (6.2) → verify GPU resources (7) |
| Change MIG layout | Drain GPU pods → recreate MIG (operator config or Step 5) → test pod (9) |
| Upgrade K3s | Server then agents, pinned channel (10), verify nodes Ready |
| Upgrade driver | Drain node → pinned reinstall (Step 3) → reboot node → test pod |
| Remove node | `kubectl drain <node> --ignore-daemonsets` → delete node → uninstall agent on host |
| Scale GPU pool | Add GPU worker; update Step 0 table first |

---

## 12. Confirmation checklist

- [ ] Every node unique hostname, time-synced, swap/sysctl per Step 2.
- [ ] GPU nodes: pinned server/open driver, Fabric Manager state ok.
- [ ] MIG layouts match Step 0; single owner (manual XOR operator).
- [ ] K3s Ready nodes; API reachable only as planned; token stored safely.
- [ ] GPU resources allocatable match plan; test pod passes (GPU + MIG).
- [ ] Operator/toolkit versions pinned; config location recorded.
- [ ] Backups/snapshots configured and restore path understood.

## 13. Reboot behavior

After node reboot, in order: driver verify (`nvidia-smi`) → MIG
recreate if manual owner (Step 5) → K3s services auto-start → GPU
resources return (operator/mig-manager or manual + device-plugin
restart) → test pod. KVM-hosted nodes: KVM guide Step 14 order first
(bindings before VM start), then this list inside the guest.

## 14. Troubleshooting

| Symptom | Check (step) |
|---|---|
| Node NotReady | CNI/sysctl/time (2), `journalctl -u k3s` |
| Pod Pending (GPU) | Node allocatable names/counts (7), tolerations (8) |
| Container sees no GPU | Toolkit runtime config (4), operator pods (7) |
| MIG profile not found | Strategy single vs mixed, layout owner (5, 7) |
| Driver mismatch errors | Node branch vs operator/CUDA image (3, 7, 9) |
| API unreachable remotely | TLS SANs, firewall 6443, KVM host publish if guest (6, KVM 9.4) |
| Broken after reboot | Step 13 order; MIG recreate |

Automation (Ansible/scripts) comes after this guide is confirmed
end-to-end on the target cluster. Until then: text commands only.
