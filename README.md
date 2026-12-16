# GPU Infrastructure Deployment Engine

Provision GPU-accelerated virtual machines on KVM/libvirt hosts, with
per-GPU MIG control and NAT-only VM networking (host gateway).

Text-only manual guides. No scripts, no Ansible automation yet —
automation follows after the manual steps are confirmed on a host
(see `docs/automation-plan.md`).

Shared references: `docs/shared/nvidia-driver.md`,
`docs/shared/mig.md`, `docs/versions.md` (version matrix),
`docs/secrets.md` (secrets policy), `CHANGELOG.md`.
Local files: `workspace/orchestrators/` (manifests, configs,
helm-values, tmp). CI: `docs-ci` (markdown lint, links, YAML).

## Hypervisors

- [KVM / libvirt](hypervisors/kvm/docs/manual-setup.md) — step-by-step
  manual setup: OS preparation, tools, storage/network, management,
  templates, GPU/MIG, VM creation, VM changes.

## Orchestrators

- [K3s](orchestrators/k3s/docs/manual-setup.md) — lightweight cluster
  on a single GPU host: drivers, MIG, GPU Operator, workloads.
- [Kubernetes (K8s)](orchestrators/k8s/docs/manual-setup.md) — vanilla
  kubeadm cluster, same GPU/MIG model.
