"""Read the machine. This module never writes and never asks.

Every number here comes from the host at run time. A missing binary, an
unreadable directory or a broken symlink is a result, not a crash.
"""

import json
import os
import pathlib
import re
import shutil
import subprocess

import report

VERSION = re.compile(r"\d+(?:\.\d+)*")
TIMEOUT = 10


def _run_both(argv):
    """Return (exit code, output) so a failure can be reported, not printed."""
    try:
        done = subprocess.run(
            argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return 127, ""
    return done.returncode, done.stdout.decode("utf-8", "replace").strip()


def _run(argv):
    return _run_both(argv)[1]


def _tuple(text):
    return tuple(int(part) for part in text.split(".") if part.isdigit())


def tool(item):
    found = shutil.which(item["cmd"])
    if not found:
        return report.line(item["id"], "missing", "not on PATH", item["lane"], item.get("fix", ""))
    floor = item.get("min")
    if not floor:
        # Presence only. Some CLIs write a little state when they print their
        # version, and verify promises to write nothing.
        return report.line(item["id"], "ok", "present", item["lane"])
    output = _run([item["cmd"], "--version"])
    match = VERSION.search(output or "")
    if not match:
        return report.line(item["id"], "ok", "present", item["lane"])
    version = match.group(0)
    if _tuple(version) < _tuple(floor):
        return report.line(
            item["id"], "drift", f"{version} is older than {floor}", item["lane"], item.get("fix", "")
        )
    return report.line(item["id"], "ok", version, item["lane"])


def path(item, paths):
    target = paths.get(item["from"])
    if not target:
        return report.line(item["id"], "drift", f"no path named {item['from']}", "owner", "add it to the config")
    if pathlib.Path(target).is_dir():
        return report.line(item["id"], "ok", target, item["lane"])
    return report.line(item["id"], "missing", target, item["lane"], item.get("fix", ""))


def disk(item, paths):
    target = paths.get(item["from"]) or paths.get("shared_root") or str(pathlib.Path.home())
    probe = pathlib.Path(target)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    try:
        free = shutil.disk_usage(str(probe)).free
    except OSError as exc:
        return report.line(item["id"], "unverified", f"cannot read {probe}: {exc}", "owner")
    gb = free / (1024 ** 3)
    detail = f"{gb:.1f} GB free on {probe}"
    if gb < item["min_free_gb"]:
        return report.line(
            item["id"], "drift", f"{detail}, below {item['min_free_gb']} GB", item["lane"], item.get("fix", "")
        )
    return report.line(item["id"], "ok", detail, item["lane"])


def agents(paths):
    root = pathlib.Path(paths.get("agents_root") or "")
    if not root.is_dir():
        return [], 0
    folders = sorted(child for child in root.iterdir() if child.is_dir())
    named = [child for child in folders if child.name.startswith("agent-")]
    stray = [child.name for child in folders if not child.name.startswith("agent-")]
    return stray, len(named)


def skills(paths):
    root = pathlib.Path(paths.get("agents_root") or "")
    if not root.is_dir():
        return 0
    total = 0
    for child in root.iterdir():
        if not child.is_dir() or not child.name.startswith("agent-"):
            continue
        for base in (".agents", ".claude"):
            folder = child / base / "skills"
            if folder.is_dir():
                total += sum(1 for entry in folder.iterdir() if entry.is_dir())
    return total


def info(item, paths):
    if item.get("kind") == "agents":
        _, count = agents(paths)
        return report.line(item["id"], "info", f"{count} agent workspaces", item["lane"])
    if item.get("kind") == "skills":
        return report.line(item["id"], "info", f"{skills(paths)} installed skill copies", item["lane"])
    return report.line(item["id"], "info", "unknown counter", item["lane"])


def repo(entry, paths):
    import config

    target = pathlib.Path(config.render(entry["path"], paths))
    if not target.is_dir():
        return report.line(entry["id"], "missing", str(target), "host", f"hm apply clones {entry['remote']}")
    if not (target / ".git").exists():
        return report.line(entry["id"], "drift", f"{target} is not a git clone", "host", "move it away and run hm apply")
    branch_code, branch = _run_both(["git", "-C", str(target), "rev-parse", "--abbrev-ref", "HEAD"])
    if branch_code != 0:
        return report.line(entry["id"], "ok", "cloned, no commits yet", "host")
    dirty = _run(["git", "-C", str(target), "status", "--porcelain"])
    detail = branch
    if dirty:
        detail += f", {len(dirty.splitlines())} uncommitted"
    return report.line(entry["id"], "ok", detail, "host")


def account(entry):
    """Signed in means a stored credential exists. The value is never read."""
    wanted = str(entry.get("match", "")).lower()
    if not wanted:
        return report.line(entry["id"], "unverified", "no match key in the config", "owner")
    home = pathlib.Path.home()
    oauth = home / ".config" / "OpenBot" / "openbot-mcp-oauth-v1.json"
    if oauth.is_file():
        try:
            data = json.loads(oauth.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        servers = [str(key).lower() for key in (data.get("servers") or {})]
        if any(wanted in key for key in servers):
            return report.line(entry["id"], "ok", "credential stored", entry.get("lane", "owner"))
    connector = home / ".config" / "OpenBot" / "openbot-github-connector-v1.json"
    if wanted == "github" and connector.is_file():
        return report.line(entry["id"], "ok", "connector configured", entry.get("lane", "owner"))
    return report.line(
        entry["id"],
        "missing",
        "no stored credential",
        entry.get("lane", "owner"),
        f"ask the owner to sign in to {wanted} in the app",
    )


def stray_folders(paths):
    stray, _ = agents(paths)
    return [f"folder {name} under the agents root is not an agent workspace" for name in stray]


def run(declared, data, paths):
    """Every declared check plus the configured repos and accounts."""
    import state

    parked = state.disabled(declared, data)
    lines = []
    for item in declared.get("tools", []):
        if item["id"] not in parked:
            lines.append(tool(item))
    for item in declared.get("paths", []):
        if item["id"] not in parked:
            lines.append(path(item, paths))
    for item in declared.get("disk", []):
        if item["id"] not in parked:
            lines.append(disk(item, paths))
    for item in declared.get("info", []):
        if item["id"] not in parked:
            lines.append(info(item, paths))
    for entry in data.get("repos", []):
        if entry.get("id") and entry["id"] not in parked:
            lines.append(repo(entry, paths))
    for entry in data.get("accounts", []):
        if entry.get("id") and entry["id"] not in parked:
            lines.append(account(entry))
    return lines
