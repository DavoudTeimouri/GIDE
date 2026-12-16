## 4. Container toolkit (bundled containerd)

K3s bundles containerd — no separate runtime install. GPU pods need
the NVIDIA Container Toolkit configured into K3s containerd.

```bash
distribution=$(. /etc/os-release; echo $ID)$VERSION_ID
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/nvidia-container-toolkit.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt update
sudo apt install -y nvidia-container-toolkit
```

Order: install K3s first (Step 6), then
`sudo nvidia-ctk runtime configure --runtime=containerd` against K3s
containerd config, merge snippet it prints, restart `k3s` service.
Record the edited config path for your K3s version.

**Customize:** toolkit version pin, configure-before/after-install
order per K3s docs, CDI vs runtime-hook mode (Step 7 decides).

Confirm: toolkit version recorded; config step planned for Step 6.2.

---
