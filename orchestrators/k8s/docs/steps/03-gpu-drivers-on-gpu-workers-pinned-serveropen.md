## 3. GPU drivers on GPU workers — pinned server/open

**Follow the shared driver guide:** `docs/shared/nvidia-driver.md`
(official repo, pinned server/open meta-package, headers, Fabric
Manager, hold, Secure Boot, verify).

**K8s-specific notes:**

- Run only on GPU workers; control-plane-only nodes need no driver.
- Bare-metal MIG containers need no AI Enterprise license.
- Record repo + branch + module flavor into Step 0.

