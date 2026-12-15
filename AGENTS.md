# GIDE: GPU Infrastructure Deployment Engine

Text-only manual guides. No scripts, no Ansible.

## Layout

- `hypervisors/kvm/docs/manual-setup.md` — KVM/libvirt manual guide.
- `orchestrators/k3s/docs/manual-setup.md` — K3s manual guide.
- `orchestrators/k8s/docs/manual-setup.md` — Kubernetes manual guide.

Rules: supported GPU (never a model), placeholders only, all steps customizable.
K3s/K8s local files ONLY under `/workspace/orchestrators/<area>/`
(manifests/, configs/, helm-values/, docs/, tmp/) — never /tmp or ~/.kube.
NVIDIA packages only from official NVIDIA repos (driver repo + nvidia.github.io toolkit + helm.ngn.nvidia.com).
Automation only after manual steps confirmed.
