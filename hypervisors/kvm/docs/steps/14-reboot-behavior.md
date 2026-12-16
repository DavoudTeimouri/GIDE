## 14. Reboot Behavior

MIG layout does not persist across reboot. After host reboot, in order:

1. Verify IOMMU (Step 3), VFIO modules, host driver, GPU inventory.
2. MIG-off GPUs: rebind PF to `vfio-pci` (Step 11A).
3. MIG-on GPUs: enable MIG, recreate instances, rediscover VFs,
   rebind VFs (Step 11B). VF BDFs may change — update Step 0 table.
4. Start NAT networks (autostart in Step 9); then start VMs (or let autostart run
   only after bindings above).

If a VM autostarted before binding, shut it down, bind, start again.
