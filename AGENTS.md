# GIDE: GPU Infrastructure Deployment Engine

Current phase: manual step-by-step guides only.

## Layout

- `hypervisors/kvm/docs/manual-setup.md` — sequential manual setup.
- `hypervisors/kvm/examples/` — reference domain XML.
- Root and KVM READMEs link to the manual guide.

Rules:

- Do not add Ansible playbooks or automation scripts until the manual
  steps are confirmed.
- Use `supported GPU`, never a GPU model.
- Keep temp files inside repo (`.gide-tmp/`), remove after use.
- Never commit local `config.yaml`.
