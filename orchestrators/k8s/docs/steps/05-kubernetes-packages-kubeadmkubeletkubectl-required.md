## 5. Kubernetes Packages — kubeadm/kubelet/kubectl (Required)

Pin one version on **all** nodes. Add pkgs.k8s.io repo for that
minor (per Kubernetes install docs), then Ubuntu/Debian pattern:

```bash
sudo apt update
sudo apt install -y kubelet=<version>-<repo-rev> kubeadm=<version>-<repo-rev> kubectl=<version>-<repo-rev>
sudo apt-mark hold kubelet kubeadm kubectl
sudo systemctl enable kubelet   # starts after join/init
kubeadm version && kubectl version --client
```

RHEL: `dnf install kubelet-<version> kubeadm-<version> kubectl-<version>`
+ versionlock. Exact revision syntax: `apt-cache madison kubeadm`.

**Customize:** version/revision pin, hold/lock, kubelet extra args
(`/etc/sysconfig/kubelet` RHEL; systemd drop-in Ubuntu) e.g.
`--node-ip=<node-lan-ip>` on multi-homed nodes.

Confirm: three tools agree on version on every node.

---
