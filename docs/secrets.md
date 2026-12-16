# Secrets policy

Secrets never live in the GIDE repo, in git history, in screenshots,
or in chat. Only in designated secret locations with restricted perms.

## Secret inventory by guide

| Secret | Produced at | Store at | Perms |
|---|---|---|---|
| K3s node-token | K3s Step 6.1 | `workspace/orchestrators/k3s/configs/` (600) | 600 |
| K3s kubeconfig | K3s Step 6.3 | `workspace/orchestrators/k3s/configs/kubeconfig/k3s.yaml` | 600 |
| K8s admin.conf | K8s Step 6.1 | `workspace/orchestrators/k8s/configs/kubeconfig/admin.conf` | 600 |
| K8s join commands (token + hash + cert key) | K8s Step 6.1 | secure vault; do not paste into repo/chat | — |
| K8s bootstrap tokens | K8s Step 7 | vault; rotate/expire per kubeadm docs | — |
| vGPU license server/token | KVM Step 12 | guest `gridd.conf` + vault | guest-local |
| Registry credentials | any registry step | imagePullSecrets / docker config, not YAML in repo | — |
| SSH private keys | Step 1 OS prep | `~/.ssh/` 600 on operator machine, not in repo | 600 |
| TLS certs/keys | ingress steps | cert-manager secrets / vault | — |

## Rules

1. Generate secrets on the target host; never paste real tokens into
   committed files. Guides use `<placeholder>` only.
2. `configs/` and `tmp/` under workspace are gitignored (see
   `.gitignore`). Verify with `git check-ignore -v <path>` before
   adding anything there.
3. Kubeconfig = full cluster admin. Limit copies, encrypt at rest on
   workstation, revoke/rotate on leak.
4. Rotate join tokens after use (`kubeadm token delete`), certs per
   `kubeadm certs renew` schedule.
5. Never commit `config.yaml`, any `*-token*`, `*.conf` with
   credentials, or `*.kubeconfig`.
6. On suspected leak: rotate immediately, then `git filter-repo`
   history scrub if committed, then force-push with team notice.

## Pre-commit check

```bash
git status --short
git diff --cached | grep -iE 'token|secret|password|BEGIN.*PRIVATE' || true
```
