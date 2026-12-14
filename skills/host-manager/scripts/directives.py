"""The owner's standing directives, carried into every agent workspace.

One file holds the block. `hm verify` compares every workspace `AGENTS.md` with
it, and `hm apply` closes only the shapes that are safe to close without a
guess: a block that is missing in a workspace whose role section is clear, or
one identical older block that every workspace already follows. A split fleet or
a doubled boundary stays owner work, so no run rewrites the wrong part of a
rules file.

This module never edits the directives file itself and never writes another
skill's folder or config.
"""

import hashlib
import pathlib
import re

AGENTS_NAME = "AGENTS.md"


def block_text(cfg):
    """The owner's directives text, or (None, path) when it is not written yet."""
    path = pathlib.Path(cfg["directives_path"])
    if not path.is_file():
        return None, path
    text = path.read_text(encoding="utf-8").strip("\n")
    if not text.startswith("# "):
        return None, path
    if not any(line.lstrip().startswith("- ") for line in text.splitlines()):
        return None, path
    return text, path


def marker(block):
    return block.splitlines()[0].strip()


def digest(block):
    return hashlib.sha256(block.encode("utf-8")).hexdigest()[:8]


def split_agents_md(text, marker_text, role_text):
    """Split AGENTS.md into head, block body and role section.

    Returns None when either boundary is missing or appears twice, because a
    guess there rewrites the wrong part of the file.
    """
    if text.count(marker_text) != 1 or text.count(role_text) != 1:
        return None
    head = text.split(marker_text, 1)[0]
    body = marker_text + text.split(marker_text, 1)[1].split(role_text, 1)[0]
    role = role_text + text.split(role_text, 1)[1]
    return head, body.strip("\n"), role


def role_name(text, role_heading):
    pattern = re.compile(rf"^{re.escape(role_heading)}\s*:\s*(.+?)\s*$", re.M)
    match = pattern.search(text)
    if not match:
        return None
    return match.group(1).strip() or None


def workspaces(paths, prefix):
    root = pathlib.Path(paths.get("agents_root") or "")
    if not root.is_dir():
        return []
    return sorted(child for child in root.iterdir()
                  if child.is_dir() and child.name.startswith(prefix))


def inspect(workspace, cfg, block, marker_text):
    role_heading = cfg["role_heading"]
    agents = workspace / AGENTS_NAME
    row = {"folder": workspace.name, "path": str(workspace), "state": "broken",
           "digest": None, "name": None, "detail": ""}
    if not agents.is_file():
        row.update(state="missing-file", detail=f"{workspace.name}/{AGENTS_NAME} is missing")
        return row
    text = agents.read_text(encoding="utf-8")
    roles = text.count(role_heading)
    marks = text.count(marker_text) if block else 0
    if roles > 1:
        row["detail"] = f"{workspace.name}/{AGENTS_NAME} has the role heading {roles} times"
        return row
    if roles == 0:
        row["detail"] = f"{workspace.name}/{AGENTS_NAME} has no {role_heading!r} section"
        return row
    if block and marks > 1:
        row["detail"] = f"{workspace.name}/{AGENTS_NAME} has the block start {marks} times"
        return row
    name = role_name(text, role_heading)
    if not name:
        row["detail"] = f"{workspace.name}/{AGENTS_NAME} role heading names no agent"
        return row
    row["name"] = name
    if marks == 1:
        parts = split_agents_md(text, marker_text, role_heading)
        if parts is None:
            row["detail"] = f"{workspace.name}/{AGENTS_NAME} boundaries are ambiguous"
            return row
        row.update(state="carries", digest=digest(parts[1]))
        return row
    row["state"] = "insertable"
    return row


def survey(cfg, paths):
    """Read the directives file and every workspace, and name the shape."""
    block, path = block_text(cfg)
    prefix = cfg.get("agent_prefix") or "agent-"
    if block is None:
        if path.is_file():
            detail = f"empty directives scaffold at {path} (no rules written)"
        else:
            detail = f"no directives file at {path}"
        return {"shape": "no-source", "source": None, "path": str(path),
                "workspaces": [], "detail": detail}
    marker_text = marker(block)
    source = digest(block)
    if marker_text.startswith("# Standing Directives"):
        return {
            "shape": "broken", "source": source, "path": str(path), "workspaces": [],
            "detail": ("the directives file's first heading cannot start with "
                       "'# Standing Directives'; the file header uses that text"),
        }
    rows = [inspect(workspace, cfg, block, marker_text)
            for workspace in workspaces(paths, prefix)]
    shape, extra = classify(rows, source)
    out = {"shape": shape, "source": source, "path": str(path),
           "marker": marker_text, "workspaces": rows}
    out.update(extra)
    out["detail"] = describe(out)
    return out


def classify(rows, source):
    bad = [row for row in rows if row["state"] in ("missing-file", "broken")]
    if bad:
        return "broken", {}
    if not rows:
        return "no-workspace", {}
    carries = [row for row in rows if row["state"] == "carries"]
    inserts = [row["folder"] for row in rows if row["state"] == "insertable"]
    digests = sorted({row["digest"] for row in carries})
    if len(digests) > 1:
        return "split", {}
    if not carries:
        return "needs-block", {"inserts": inserts}
    digest_value = digests[0]
    if digest_value == source:
        if inserts:
            return "needs-block", {"inserts": inserts, "carried": digest_value}
        return "in-sync", {"carried": digest_value}
    return "all-follow-older", {"carried": digest_value, "inserts": inserts}


def describe(result):
    shape = result["shape"]
    rows = result["workspaces"]
    if shape == "no-source":
        return result["detail"]
    if shape == "no-workspace":
        return "no agent workspaces yet"
    if shape == "in-sync":
        return f"one block {result['source']} across {len(rows)} workspace(s)"
    if shape == "needs-block":
        names = ", ".join(result.get("inserts", [])) or "none"
        return f"{len(result.get('inserts', []))} workspace(s) carry no block: {names}"
    if shape == "all-follow-older":
        tail = ""
        if result.get("inserts"):
            tail = f"; {len(result['inserts'])} workspace(s) carry no block"
        return (f"every workspace carries {result['carried']}, the directives file "
                f"is {result['source']}{tail}")
    if shape == "split":
        parts = [f"{row['folder']}={row['digest']}" for row in rows]
        return f"workspaces disagree: {', '.join(parts)}"
    if shape == "broken":
        reasons = [row["detail"] for row in rows
                   if row["state"] in ("missing-file", "broken")] or [result.get("detail", "")]
        more = f" (+{len(reasons) - 1} more)" if len(reasons) > 1 else ""
        return f"{reasons[0]}{more}"
    return shape


def apply_workspaces(cfg, paths, dry=False):
    """Carry the block into every workspace only when the shape is safe."""
    result = survey(cfg, paths)
    if result["shape"] not in ("all-follow-older", "needs-block"):
        return []
    block, _path = block_text(cfg)
    marker_text = result["marker"]
    role_heading = cfg["role_heading"]
    changed = []
    for row in result["workspaces"]:
        agents = pathlib.Path(row["path"]) / AGENTS_NAME
        text = agents.read_text(encoding="utf-8")
        if row["state"] == "insertable":
            header = f"# Standing Directives ({row['name']})\n\n{cfg['header_note']}\n\n"
            index = text.index(role_heading)
            head = text[:index].rstrip("\n")
            role = text[index:]
            pieces = [piece for piece in (head, header + block, role) if piece]
            new = "\n\n".join(pieces)
            if not new.endswith("\n"):
                new += "\n"
            verb = "inserted"
        elif row["state"] == "carries" and row["digest"] != result["source"]:
            parts = split_agents_md(text, marker_text, role_heading)
            if parts is None:
                continue
            head, _body, role = parts
            new = f"{head}{block}\n\n{role}"
            verb = "updated"
        else:
            continue
        if new == text:
            continue
        if not dry:
            agents.write_text(new, encoding="utf-8")
        if dry:
            shown = "would insert" if verb == "inserted" else "would update"
        else:
            shown = verb
        changed.append(f"{shown} directives in {agents}")
    return changed
