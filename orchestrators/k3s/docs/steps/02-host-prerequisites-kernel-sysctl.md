## 2. Host prerequisites (kernel, sysctl)

```bash
echo -e "overlay\nbr_netfilter" | sudo tee /etc/modules-load.d/k3s.conf
sudo modprobe overlay br_netfilter

cat <<'EOF' | sudo tee /etc/sysctl.d/99-k3s.conf
net.bridge.bridge-nf-call-iptables  = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.ipv4.ip_forward                 = 1
EOF
sudo sysctl --system
sysctl net.ipv4.ip_forward net.bridge.bridge-nf-call-iptables
```

Host networking is direct: node IP on the LAN NIC, default route via
site gateway (OS installer Step 1). K3s CNI (flannel default) routes
pod traffic stays inside this single node. Firewall: Step 9.

**Customize:** sysctl values required by CNI; time source; journald sizing.

Confirm: forwarding=1, modules loaded, `ip route` via LAN gateway.

---
