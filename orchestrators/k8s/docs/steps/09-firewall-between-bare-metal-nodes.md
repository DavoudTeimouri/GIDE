## 9. Firewall between bare-metal nodes

Node IPs are LAN-reachable by design; firewall scopes flows:

| Port | From → To | Purpose |
|---|---|---|
| 6443/TCP | admins/workers → control plane | API |
| 2379–2380/TCP | control plane ↔ control plane | etcd (HA) |
| 10250/TCP | control plane → all nodes | kubelet |
| 10259/TCP, 10257/TCP | control-plane internal | scheduler/cmgr |
| CNI ports (Flannel 8472/UDP; Calico/Cilium per docs) | node ↔ node | overlay |
| 80/443/TCP | clients → ingress publish IP | workloads |

UFW (Ubuntu) / firewalld (RHEL) per node, sources scoped to cluster
CIDRs/admin subnets where possible. etcd/kubelet never WAN-open.

**Customize:** CNI port set, API/ingress source CIDRs, LB IP pool.

Confirm after enable: nodes Ready, cross-node pod ping still works.

---
