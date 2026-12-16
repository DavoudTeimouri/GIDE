## 13. Confirmation checklist

- [ ] Swap off, sysctl ok, nodes Ready with CNI + CoreDNS (1–2, 6–7).
- [ ] containerd systemd-cgroup + toolkit consistent (4).
- [ ] GPU nodes pinned server/open driver (3); MIG owner single (8).
- [ ] Required addons up: CNI, ingress, storage (default class), metrics (8).
- [ ] Firewall scoped per Step 9; cross-node pods work.
- [ ] GPU test pod passes (10); backups/upgrade path understood (11).
- [ ] Project isolation: quota Forbidden at ceiling, cross-namespace
      RBAC denied, pool labels + PSS restricted (10A).
