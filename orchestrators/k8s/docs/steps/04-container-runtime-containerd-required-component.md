## 4. Container runtime — containerd (required component)

kubeadm does not bundle a runtime. Install system containerd:

```bash
sudo apt update
sudo apt install -y containerd
sudo mkdir -p /etc/containerd
containerd config default | sudo tee /etc/containerd/config.toml >/dev/null
sudo sed -i 's/SystemdCgroup = false/SystemdCgroup = true/' /etc/containerd/config.toml
sudo systemctl enable --now containerd
ctr version
```

GPU workers additionally: NVIDIA Container Toolkit, configured into
containerd (operator/CDI may refine later, Step 8):

```bash
distribution=$(. /etc/os-release; echo $ID)$VERSION_ID
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/nvidia-container-toolkit.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt update && sudo apt install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=containerd
sudo systemctl restart containerd
```

**Customize:** containerd version pin, registry mirrors/auth
(`/etc/containerd/certs.d/`), CDI vs runtime hooks (Step 8),
`SystemdCgroup=true` must match kubelet cgroup driver (Step 5).

Confirm: containerd active, systemd cgroups, toolkit recorded.

---
