## 14. Troubleshooting

| Symptom | Check (step) |
|---|---|
| Node NotReady | `journalctl -u k3s`, flannel/CoreDNS (6) |
| Pod Pending (GPU) | Allocatable names/counts (7) |
| Container sees no GPU | Toolkit merge + restart (4, 6.2), operator (7) |
| MIG profile missing | Strategy + layout owner (5, 7) |
| API unreachable | TLS SANs (6.1), firewall 6443 (9), LAN IP (1) |
| Broken after reboot | Step 12 reboot order |
| Project pod Forbidden/GPU starved | quota at ceiling (10A.3), MIG key mismatch (10A.4), RBAC (10A.2) |
| User grabs all GPUs | missing quota/limits — apply 10A.3 + 10A.5 |

Automation (Ansible/scripts) comes after this guide is confirmed
end-to-end on the target server. Until then: text commands only.
