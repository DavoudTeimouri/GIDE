## 7. Management tools (local and remote)

### Local (on host)

```bash
virsh list --all            # domain states
virsh dominfo <vm>          # CPU/RAM/autostart info
virsh dumpxml <vm>          # current XML
virt-top                  # live domains (install: virt-top package)
sudo journalctl -u libvirtd -f   # libvirt logs
```

### Remote over SSH (recommended)

Host side: `ssh` server running, admin key in `authorized_keys`.
User running `virsh` remotely needs `libvirt` group (Step 4) or
polkit auth. Test:

```bash
virsh -c qemu+ssh://<user>@<host>/system list --all
ssh <user>@<host> virsh list --all
```

**Customize:** socket path (`qemu:///system` local rootful default;
consider `qemu:///session` for unprivileged user domains), SSH port,
`~/.ssh/config` host alias, key-only login. For TLS/TCP libvirt
(`libvirtd.conf` `listen_tls`, `auth-tls`) follow libvirt TLS docs —
do not expose unauthenticated TCP libvirt to a network.

### Browser / GUI (optional)

- **Cockpit** (`cockpit-machines`): `https://<host>:9090`, VM create/
  console/snapshots. Customize: firewall rule for 9090, TLS cert.
- **virt-manager** (from your workstation): connects via SSH to
  `qemu+ssh://...` above. Customize: graphics type (SPICE/VNC).

Confirm: remote `virsh list` works without password prompts in your
terminal (key auth) and shows the same domains as local.

---
