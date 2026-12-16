# Per-project GPU isolation (RBAC + ResourceQuota + MIG pools) User/project isolation: block all-GPU access, assign per-namespace GPU quotas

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

## Per-project GPU isolation (RBAC + ResourceQuota + MIG pools)1 Design the allocation table (Step 0 extension)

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

## Per-project GPU isolation (RBAC + ResourceQuota + MIG pools)2 Namespaces + RBAC per project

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

## Per-project GPU isolation (RBAC + ResourceQuota + MIG pools)3 ResourceQuota — the hard GPU ceiling per namespace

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
cp workspace/orchestrators/k8s/manifests/gpu-quota.example.yaml workspace/orchestrators/k8s/tmp/gpu-quota-<team-a>.yaml
kubectl apply -f workspace/orchestrators/k8s/tmp/gpu-quota-<team-a>.yaml
kubectl describe quota -n <team-a>
rm workspace/orchestrators/k8s/tmp/gpu-quota-<team-a>.yaml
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

## Per-project GPU isolation (RBAC + ResourceQuota + MIG pools)4 MIG strategy choice for isolation

| Need | Strategy (Step 8) | Quota keys |
|---|---|---|
| Simple count split, whole GPUs | single / MIG-off | `nvidia.com/gpu` |
| Per-project slices, mixed sizes | `mixed` + migManager layouts per project | `nvidia.com/mig-<profile>` per profile |
| One profile for everyone | `single` with that profile | `nvidia.com/gpu` (plugin renames) |

Mixed layouts are owned by migManager ConfigMap: changing a
project's slice size = drain its pods → edit layout → recreate
instances → test pod (Step 10). Manual layouts and migManager
must not both own the same GPU.

## Per-project GPU isolation (RBAC + ResourceQuota + MIG pools)5 Pod rules users must follow (publish as project template)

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
