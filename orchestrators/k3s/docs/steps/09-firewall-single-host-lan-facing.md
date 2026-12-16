## 9. Firewall (single host, LAN-facing)

Default K3s opens what it needs locally. Enforce LAN policy:

```bash
sudo ufw allow 6443/tcp comment 'k3s api'
sudo ufw allow 80,443/tcp comment 'ingress'
sudo ufw allow from <admin-subnet> to any port 22 proto tcp
sudo ufw enable && sudo ufw status numbered
```

RHEL: firewalld equivalents. Never expose etcd (2379/2380, embedded
mode) or kubelet (10250) beyond localhost/LAN admin need.
CNI ports matter node↔node only — single node needs none externally
unless you later add agents (then follow K3s networking docs).

**Customize:** API source CIDRs, ingress HTTP/HTTPS, SSH scope.

Confirm: API/ingress reachable as planned; etcd/kubelet not LAN-open.

---
