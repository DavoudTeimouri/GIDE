# Automation plan (deferred until manual confirmation)

Manual guides are the source of truth. Automation comes **after** each
guide's confirmation checklist passes on a target host/cluster. Until
then: text commands only.

## Principles

1. Ansible for host prep + VM deploy. Bash only for thin hypervisor
   helpers. No Python deploy logic in production paths.
2. Idempotent roles, one per guide section. Each role maps to a step
   file under `docs/steps/`.
3. Fail closed: roles abort on unexpected state rather than mutate.
   No auto driver selection, no global module blacklist, no killing
   GPU processes.
4. Secrets only from vault, never variables in playbooks committed.
5. Dry-run first (`--check`), then explicit `--yes` for mutating ops.

## Role mapping (KVM example)

| Role | Source step | Notes |
|---|---|---|
| `os-prep` | steps/01 | hostname, users, ssh keys, updates |
| `bios-iommu` | steps/02–03 | kernel params + vfio modules |
| `nvidia-driver` | docs/shared/nvidia-driver.md | pinned repo + packages + hold |
| `libvirt` | steps/04–05 | packages, pools, services |
| `host-network` | steps/06 | uplink, forwarding, firewall |
| `nat-network` | steps/09 | libvirt NAT networks |
| `template` | steps/10 | base VM + clones |
| `gpu-mig` | docs/shared/mig.md | per-GPU on/off + instances |
| `vm-gpu` | steps/12 | hostdev attach, managed=no |

## Orchestrators

- K3s: single playbook per Step 1–9; operator via Helm values file.
- K8s: roles per required component (containerd, kube packages,
  control plane, CNI, workers, GPU operator, ingress, storage, metrics).
- Isolation roles generate namespace + RBAC + ResourceQuota from the
  allocation table (docs/isolation.md) — never cluster-admin for users.

## Entry criteria per role

- Manual step confirmed on at least one host.
- Step-0 plan table exists as structured data (YAML inventory).
- Version matrix (docs/versions.md) matches what role will install.

## Exit criteria per role

- `--check` diff matches the manual commands.
- Post-role verify step equals the guide's Confirm block.
- Rollback documented (unbind/undefine/purge paths).
