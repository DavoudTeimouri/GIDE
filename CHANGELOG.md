# Changelog

## Unreleased

- Restructure: per-step files under `docs/steps/` with TOC indexes.
- Deduplicate: `docs/shared/nvidia-driver.md`, `docs/shared/mig.md`.
- Add `docs/versions.md` version pinning matrix.
- Move isolation to `docs/isolation.md` per orchestrator (was Step 10A).
- Add topology diagrams (K3s single-node, K8s cluster).
- Add `docs/secrets.md`, `docs/automation-plan.md`.
- Move all local files into repo `workspace/orchestrators/`.
- Add docs CI (markdown lint, link check, YAML validate).

## e743d17

- Fix 8 review bugs: README NAT-only, `-open` driver meta-package,
  step cross-references.

## 6facfc6

- K3s/K8s workspace file layout, official NVIDIA repos.

## 8ad7fd5

- Per-project GPU isolation: namespace quotas, RBAC, MIG pools.

## 66077a3

- Orchestrators bare-metal only: K3s single-server, K8s with required
  components.

## c1b5c27

- Add K3s and Kubernetes (kubeadm) manual guides.

## 3bd0e4b

- Pinned server/open driver + Fabric Manager, no auto-install.
