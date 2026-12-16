## 5. MIG Preparation on This Server

**Follow the shared MIG guide:** `docs/shared/mig.md`
(per-GPU on/off, profile listing, instance creation with `-C`,
destroy, reboot behavior).

**K3s-specific notes:**

- No VFIO/VF step — bare-metal containers use MIG devices directly.
- One owner per GPU: manual (this step) XOR operator MIG manager
  (Step 7). Never both on the same GPU.
- MIG is not persistent across reboot: recreate in Step 12 reboot
  order, or let the operator MIG manager own it.
- Record layout per Step 0.

