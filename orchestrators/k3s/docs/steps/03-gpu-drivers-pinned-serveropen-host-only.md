## 3. GPU Drivers — Pinned Server/Open (Host Only)

Pre-checks:

```bash
uname -r
mokutil --sb-state 2>/dev/null || true
lspci -Dnn | grep -i nvidia
lsmod | grep nouveau || echo "nouveau not loaded"
dpkg -l | grep -E "nvidia|fabricmanager" || echo "no nvidia packages yet"
```

**Follow the shared driver guide:** `docs/shared/nvidia-driver.md`
(official repo, pinned server/open meta-package, headers, Fabric
Manager, hold, Secure Boot, verify).

**K3s-specific notes:**

- Install on this host only; pods install no driver.
- Bare-metal MIG containers need **no** AI Enterprise license.
- Record repo + branch + module flavor into Step 0.
- After `nvidia-smi` passes, continue to container toolkit (Step 4).

