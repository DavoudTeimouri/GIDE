## 2. Host Prerequisites (Every Node)

```bash
cat <<'EOF' | sudo tee /etc/modules-load.d/k8s.conf
overlay
br_netfilter
EOF
sudo modprobe overlay br_netfilter

cat <<'EOF' | sudo tee /etc/sysctl.d/99-kubernetes-cri.conf
net.bridge.bridge-nf-call-iptables  = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.ipv4.ip_forward                 = 1
EOF
sudo sysctl --system
```

Host networking: static IPs on LAN NICs, routes via site gateway
(OS-level, Step 1). Node↔node traffic flows directly between node
IPs directly (switch/router only forwards IP packets; pod overlay
is carried by CNI encapsulation/routing between node IPs).

**Customize:** sysctl per CNI choice; multi-homed nodes need
`--node-ip` discipline (Step 5 kubelet args).

Confirm: forwarding=1, modules loaded.

---
