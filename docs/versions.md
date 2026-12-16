# Version pinning matrix

Single source of truth for pinned versions across all guides. Edit
this file when bumping anything; guides reference it. Upgrade as a
compatible set after checking NVIDIA/K8s compatibility matrices.

| Component | Pin | Where set |
|---|---|---|
| GPU driver branch (server/open) | `<branch>` | Step-0 plan in each guide |
| NVIDIA CUDA repo keyring | current from NVIDIA docs (rotates) | docs/shared/nvidia-driver.md |
| NVIDIA Container Toolkit | `<version>` | toolkit install step per guide |
| GPU Operator chart + app | `<chart-version>` + matching app | helm-values/gpu-operator.yaml per orchestrator |
| K3s | `<pinned-version>` | K3s Step 6.1 `INSTALL_K3S_VERSION` |
| Kubernetes (kubeadm/kubelet/kubectl) | `<v1.xx.y>` + repo revision | K8s Step 5 |
| containerd | `<version>` | K8s Step 4 |
| CNI plugin + manifest | `<product + version>` | K8s Step 6.2 |
| Ingress controller chart | `<chart-version>` | K8s Step 8.2 |
| Storage CSI | `<product + version>` | K8s Step 8.3 |
| metrics-server manifest | `<version>` | K8s Step 8.4 |
| DCGM exporter | matches operator | GPU Operator values |

## Compatibility checks before any bump

1. Driver branch supports GPU + kernel + distro (NVIDIA matrix).
2. CUDA toolkit version ≤ driver CUDA version (`nvidia-smi` header).
3. GPU Operator chart version ↔ driver/toolkit versions.
4. K3s/K8s version ↔ operator/CNI/ingress compatibility.
5. vGPU host component (KVM plan A) matches driver branch + guest driver.

## Upgrade order

Control plane first (K8s), then workers; GPU workers: drain GPU pods
→ pinned reinstall driver → reboot → test pod. K3s single-server:
pinned channel, one minor at a time. Record every change here and in
CHANGELOG.md.
