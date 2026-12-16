# GIDE workspace files — K3s + Kubernetes (bare metal)

All local files for K3s/K8s live under `workspace/orchestrators/`.
Nothing for these guides goes to `/tmp`, `$HOME`, or repo `.gide-tmp/`.

```
workspace/orchestrators/
  k3s/
    manifests/          kubectl-applyable YAML (quotas, test pods, ingress)
    configs/kubeconfig/ kubeconfig copies (SECRETS — never commit, chmod 600)
    docs/               local notes / recorded Step-0 plans
    tmp/                scratch (test manifests, renders) — clean after use
  k8s/
    manifests/          kubectl-applyable YAML (quotas, CRP/CNI refs, test pods)
    configs/            kubeadm configs, containerd config snippets, kubeconfig
    helm-values/        GPU Operator / ingress / storage values YAML
    docs/               local notes / recorded Step-0 plans
    tmp/                scratch — clean after use
```

Rules:
- Secrets (kubeconfig, node-token copies, join commands) only under
  `configs/`, mode 600, never copied into the GIDE repo.
- Manifests in `manifests/` are apply-ready copies; guides apply from here.
- `tmp/` is wiped after each session; never store the only copy there.

Official NVIDIA repositories used by both guides (verify before use):
- Driver (server/open): NVIDIA CUDA repo `https://developer.download.nvidia.com/compute/cuda/repos/<distro>/...`
  (signed repo per NVIDIA datacenter driver docs), **or** distro
  `multiverse`/vendor packages pinned to one branch — never auto-install.
- Container toolkit: `https://nvidia.github.io/libnvidia-container/<distro>/...`
- GPU Operator Helm: `https://helm.ngn.nvidia.com/nvidia`
