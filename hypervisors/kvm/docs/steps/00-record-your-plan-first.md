## 0. Record Your Plan First

Fill this table before changing anything. Everything later reads from it.

| Item | Your value |
|---|---|
| Host OS + version | `<e.g. Ubuntu Server 24.04 LTS>` |
| Hostname | `<gpuhost01>` |
| Admin user | `<user>` |
| Uplink NIC (physical network) | `<eno1>` |
| Host IP / gateway / DNS (uplink) | `<host-ip>/<prefix>, via <gateway>, dns <dns>` |
| NAT network name / bridge / subnet | `<default / virbr0 / 192.168.122.0/24>` |
| Guest gateway (= host virbr IP) | `<192.168.122.1>` |
| Published services (host port → guest IP:port) | `<none or list, Step 9>` |
| GPU driver branch (host) | `<branch>` |
| GPU driver — whole-GPU guests | `<server/open; branch>` |
| GPU driver — MIG/vGPU guests | `<AI Enterprise vGPU; branch or none>` |
| CUDA / container toolkit (where) | `<host / guest / none>` |
| Storage pool path (host) | `<e.g. /var/lib/libvirt/images>` |
| Template (golden image) name | `<tpl-<os>>` |
| NAT subnet | `<192.168.122.0/24>` |
| SSH listen / Remote access | `<ssh on host, virsh over SSH>` |

GPU plan (one row per physical GPU):

| GPU index | Physical BDF | MIG on/off | MIG layout (profiles × count) | VM name | Guest GPU source |
|---|---|---|---|---|---|
| 0 | `<bdf>` | on | `<profile×n, ...>` | `<vm>` | VF BDF (Step 12) |
| 1 | `<bdf>` | on | `<profile×n, ...>` | `<vm>` | VF BDF (Step 12) |
| 2 | `<bdf>` | on | `<profiles>` | `<vm>` | VF BDF |
| 3 | `<bdf>` | on | `<full-profile>` | `<vm>` | VF BDF |
| 4 | `<bdf>` | off | none | `<vm>` | PF BDF |
| 5 | `<bdf>` | off | none | `<vm>` | PF BDF |
| 6 | `<bdf>` | off | none | `<vm>` | PF BDF |
| 7 | `<bdf>` | off | none | `<vm>` | PF BDF |

Rules: MIG on/off is **per physical GPU**. One MIG instance → one VM.
Whole GPU → one VM. At least some GPUs MIG on, some MIG off, when that
split is intended. VM networking is NAT-only through the host
(Step 9); no bridged/passthrough NICs, no guest route off-host (6.5).

**Customize:** rename VMs, resize the table to your GPU count, change
the MIG layout column. Later steps never hardcode these values.

Confirm: every row filled, every VM has exactly one GPU source.

---
