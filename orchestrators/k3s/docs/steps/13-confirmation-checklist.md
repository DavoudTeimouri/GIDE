## 13. Confirmation Checklist

- [ ] Single node Ready with control-plane + worker roles (6.1).
- [ ] Pinned server/open driver; Fabric Manager ok (3). Toolkit merged (6.2).
- [ ] MIG layouts match Step 0; one owner (5/7). Test pod passes (10).
- [ ] Project isolation: quota Forbidden at ceiling, cross-namespace
      RBAC denied, PSS restricted (10A).
- [ ] Firewall: API/ingress as planned; etcd/kubelet LAN-closed (9).
- [ ] Backups/snapshots configured off-host (11).
