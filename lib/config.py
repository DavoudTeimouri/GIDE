"""Config loading. Uses PyYAML when installed, else stdlib subset parser.

Subset parser covers the shape used by config.example.yaml / config.yaml:
nested maps, lists of maps/scalars, inline []/{}, quoted strings, ints,
bools, comments. Enough for GIDE inventory files; full YAML needs PyYAML.
"""
import re


def _strip_comment(line):
    in_s = in_d = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif ch == "#" and not in_s and not in_d and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def _scalar(tok):
    tok = tok.strip()
    if tok == "" or tok == "~" or tok.lower() == "null":
        return None
    if tok == "[]":
        return []
    if tok == "{}":
        return {}
    if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in "\"'":
        return tok[1:-1]
    if tok.lower() == "true":
        return True
    if tok.lower() == "false":
        return False
    try:
        return int(tok)
    except ValueError:
        pass
    try:
        return float(tok)
    except ValueError:
        return tok


def parse_yaml_subset(text):
    lines = []
    for raw in text.splitlines():
        if raw.strip() in ("---", "..."):
            continue
        stripped = _strip_comment(raw)
        if not stripped.strip():
            continue
        indent = len(stripped) - len(stripped.lstrip(" "))
        lines.append((indent, stripped.strip()))
    pos = [0]

    def parse_block(indent):
        if pos[0] >= len(lines):
            return None
        if lines[pos[0]][1].startswith("-"):
            out = []
            while pos[0] < len(lines) and lines[pos[0]][0] == indent and lines[pos[0]][1].startswith("-"):
                content = lines[pos[0]][1][1:].strip()
                if not content:  # nested block under bare "-"
                    pos[0] += 1
                    out.append(parse_block(lines[pos[0]][0]) if pos[0] < len(lines) else None)
                elif ":" in content and not content.startswith(('"', "'")):
                    # inline first key of a mapping item; following keys indent+2
                    key, _, rest = content.partition(":")
                    item = {}
                    pos[0] += 1
                    if rest.strip():
                        item[key.strip()] = _scalar(rest)
                    else:
                        item[key.strip()] = (
                            parse_block(lines[pos[0]][0])
                            if pos[0] < len(lines) and lines[pos[0]][0] > indent
                            else None
                        )
                    while pos[0] < len(lines) and lines[pos[0]][0] == indent + 2 and not lines[pos[0]][1].startswith("-"):
                        k2, _, r2 = lines[pos[0]][1].partition(":")
                        pos[0] += 1
                        if r2.strip():
                            item[k2.strip()] = _scalar(r2)
                        else:
                            item[k2.strip()] = (
                                parse_block(lines[pos[0]][0])
                                if pos[0] < len(lines) and lines[pos[0]][0] > indent + 2
                                else None
                            )
                    out.append(item)
                else:
                    out.append(_scalar(content))
                    pos[0] += 1
            return out
        out = {}
        while pos[0] < len(lines) and lines[pos[0]][0] == indent and not lines[pos[0]][1].startswith("-"):
            key, _, rest = lines[pos[0]][1].partition(":")
            pos[0] += 1
            if rest.strip():
                out[key.strip()] = _scalar(rest)
            else:
                out[key.strip()] = (
                    parse_block(lines[pos[0]][0])
                    if pos[0] < len(lines) and lines[pos[0]][0] > indent
                    else None
                )
        return out

    return parse_block(0) if lines else {}


def load_config(path):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    try:
        import yaml  # optional; not a hard dependency
        return yaml.safe_load(text)
    except ImportError:
        return parse_yaml_subset(text)


def gpu_by_index(cfg):
    return {int(g["index"]): g for g in cfg.get("gpus", [])}
