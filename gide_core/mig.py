"""nvidia-smi MIG control. Command builders + parsers pure/testable;
live wrappers take an injectable runner (argv list -> stdout)."""
import re
import subprocess


def run(argv):
    p = subprocess.run(argv, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"{' '.join(argv)}\n{p.stdout}{p.stderr}".strip())
    return p.stdout


def enable_cmd(gpu_index):
    return ["nvidia-smi", "-i", str(gpu_index), "-mig", "1"]


def disable_cmd(gpu_index):
    return ["nvidia-smi", "-i", str(gpu_index), "-mig", "0"]


def create_cmd(gpu_index, profile_ids):
    return ["nvidia-smi", "mig", "-i", str(gpu_index), "-cgi", ",".join(str(i) for i in profile_ids), "-C"]


def destroy_cmd(gpu_index, gi_ids=None):
    cmd = ["nvidia-smi", "mig", "-i", str(gpu_index), "-dgi"]
    if gi_ids:
        cmd += ["-gi", ",".join(str(i) for i in gi_ids)]
    return cmd


def parse_lgip(text):
    """Parse `nvidia-smi mig -lgip` table -> [{gpu,name,id,free,total}]."""
    out = []
    for m in re.finditer(r"\|\s*(\d+)\s+(MIG\s+\S+)\s+(\d+)\s+(\d+)/(\d+)", text):
        out.append({
            "gpu": int(m.group(1)), "name": m.group(2).strip(),
            "id": int(m.group(3)), "free": int(m.group(4)), "total": int(m.group(5)),
        })
    return out


def profile_id(profiles, name):
    want = name if name.startswith("MIG") else f"MIG {name}"
    for p in profiles:
        if p["name"] == want:
            return p["id"]
    raise ValueError(f"profile {want!r} not on this GPU; available: {[p['name'] for p in profiles]}")


def parse_mig_current(q_text):
    m = re.search(r"MIG Mode\s*\n\s*Current\s*:\s*(\w+)", q_text)
    return m.group(1) if m else None


def parse_create_output(text):
    """-> [(gi_id, profile_name, profile_id)] from -cgi success lines."""
    return [
        (int(a), b.strip(), int(c))
        for a, b, c in re.findall(r"Successfully created GPU instance ID\s+(\d+).*?profile\s+(MIG\s+\S+)\s+\(ID\s+(\d+)\)", text)
    ]


def current_mig_mode(gpu_index, runner=run):
    return parse_mig_current(runner(["nvidia-smi", "-q", "-i", str(gpu_index)]))


def list_profiles(gpu_index, runner=run):
    return parse_lgip(runner(["nvidia-smi", "mig", "-lgip", "-i", str(gpu_index)]))


def apply_gpu_policy(gpu_cfg, runner=run, log=print):
    """Enable MIG + create instances, or destroy + disable. Returns cmds run.
    Assumes no VM/process uses the GPU. Skips enable if already enabled."""
    idx = int(gpu_cfg["index"])
    cmds = []
    if gpu_cfg.get("mig"):
        if current_mig_mode(idx, runner) != "Enabled":
            cmds.append(enable_cmd(idx))
            log(runner(enable_cmd(idx)))
        want = []
        for inst in gpu_cfg.get("instances") or []:
            want += [inst["profile"]] * int(inst.get("count", 1))
        if want:
            profiles = list_profiles(idx, runner)
            ids = [profile_id(profiles, p) for p in want]
            cmds.append(create_cmd(idx, ids))
            log(runner(create_cmd(idx, ids)))
    else:
        cmds.append(destroy_cmd(idx))
        try:
            log(runner(destroy_cmd(idx)))
        except RuntimeError:
            pass  # no instances to destroy
        cmds.append(disable_cmd(idx))
        log(runner(disable_cmd(idx)))
    return cmds


def plan_gpu_policy(gpu_cfg, profiles=None):
    """Human-readable commands for `gide.py plan` (no execution, no probing)."""
    idx = int(gpu_cfg["index"])
    lines = []
    if gpu_cfg.get("mig"):
        lines.append(" ".join(enable_cmd(idx)) + "   # skip if already Enabled")
        want = []
        for inst in gpu_cfg.get("instances") or []:
            want += [inst["profile"]] * int(inst.get("count", 1))
        if want:
            if profiles:
                ids = [profile_id(profiles, p) for p in want]
                lines.append(" ".join(create_cmd(idx, ids)))
            else:
                lines.append(f"nvidia-smi mig -i {idx} -cgi <profile-ids for {','.join(want)}> -C   # ids from -lgip on host")
    else:
        lines.append(" ".join(destroy_cmd(idx)) + "   # no-op if no instances")
        lines.append(" ".join(disable_cmd(idx)))
    return lines
