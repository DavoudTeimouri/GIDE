# GIDE: GPU Infrastructure Deployment Engine

Text-only manual guides. No scripts, no Ansible.

## Layout

- `hypervisors/kvm/docs/manual-setup.md` — KVM/libvirt manual guide.
- `orchestrators/k3s/docs/manual-setup.md` — K3s manual guide.
- `orchestrators/k8s/docs/manual-setup.md` — Kubernetes manual guide.

Rules: supported GPU (never a model), placeholders only, temp files
inside repo (`.gide-tmp/`) removed after use, all steps customizable.
Automation only after manual steps confirmed.
