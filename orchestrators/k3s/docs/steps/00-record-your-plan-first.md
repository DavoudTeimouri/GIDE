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

GPU plan (this single server) + **project allocation table** in `docs/isolation.md`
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
