# GIDE: GPU Infrastructure Deployment Engine

Multi-hypervisor GPU provisioning. Current backend: KVM (Ansible + bash).

## Layout

- `hypervisors/kvm/` — playbooks, bash scripts, guides. See its README.
- `scripts/kvm.sh` — entrypoint.

Rules: Ansible = host prep + VM deploy. Bash = hypervisor operations.
New hypervisor: `hypervisors/<name>/` + `scripts/<name>.sh`.
Keep temp files inside repo (`.gide-tmp/`), remove after use. Never commit `config.yaml`.
