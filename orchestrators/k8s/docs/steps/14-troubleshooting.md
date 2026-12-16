## 14. Troubleshooting

| Symptom | Check (step) |
|---|---|
| Node NotReady | CNI installed + CIDR match (6), kubelet logs (7) |
| Join token/hash fails | Fresh token, time sync, API endpoint (6–7) |
| Pod Pending (GPU) | Resource names/counts (8), taints (7) |
| Container no GPU | Toolkit/containerd (4), operator (8) |
| No default StorageClass | Storage addon failed/skipped (8.3) |
| Ingress 404/no route | Ingress class/hosts, publish IP (8.2) |
| Broken after reboot | Step 12 reboot order |
| Project pod Forbidden/starved | quota ceiling/key (10A.3-4), RBAC (10A.2), pool label (10A.1/5) |
| User grabs all GPUs | missing quota/limits — apply 10A.3 + 10A.5 |

Automation (Ansible/scripts) comes after this guide is confirmed
end-to-end on the target cluster. Until then: text commands only.
