"""Read the machine. This module never writes and never asks.

Every number here comes from the host at run time. A missing binary, an
unreadable directory or a broken symlink is a result, not a crash.
"""

import json
import os
import pathlib
import re
import shutil
import sqlite3
import subprocess
from datetime import datetime, timezone

import report

VERSION = re.compile(r"\d+(?:\.\d+)*")
TIMEOUT = 10
STAMP = "%Y-%m-%dT%H:%M:%SZ"
DASHBOARD_PAGES = "openbot-dashboard-pages-v1.json"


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


def agents(paths, prefix="agent-"):
    root = pathlib.Path(paths.get("agents_root") or "")
    if not root.is_dir():
        return [], 0
    folders = sorted(child for child in root.iterdir() if child.is_dir())
    named = [child for child in folders if child.name.startswith(prefix)]
    stray = [child.name for child in folders if not child.name.startswith(prefix)]
    return stray, len(named)


def skills(paths, prefix="agent-"):
    root = pathlib.Path(paths.get("agents_root") or "")
    if not root.is_dir():
        return 0
    total = 0
    for child in root.iterdir():
        if not child.is_dir() or not child.name.startswith(prefix):
            continue
        for base in (".agents", ".claude"):
            folder = child / base / "skills"
            if folder.is_dir():
                total += sum(1 for entry in folder.iterdir() if entry.is_dir())
    return total


def info(item, paths, prefix="agent-"):
    if item.get("kind") == "agents":
        _, count = agents(paths, prefix)
        return report.line(item["id"], "info", f"{count} agent workspaces", item["lane"])
    if item.get("kind") == "skills":
        return report.line(item["id"], "info", f"{skills(paths, prefix)} installed skill copies",
                           item["lane"])
    return report.line(item["id"], "info", "unknown counter", item["lane"])


CHAT_TABLES = ("projection_agents", "projection_threads", "projection_thread_messages")


def chat_store_path(data):
    if data.get("chat_db_path"):
        return pathlib.Path(data["chat_db_path"])
    return openbot_dir() / "openbot.db"


def chat_store(item, data):
    """The local OpenBot chat store exists and holds the tables a reader needs."""
    lane = item.get("lane", "owner")
    fix = item.get("fix", "")
    target = chat_store_path(data)
    if not target.is_file():
        return report.line(item["id"], "missing", f"no chat store at {target}", lane, fix)
    try:
        db = sqlite3.connect(f"file:{target}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error as exc:
        return report.line(item["id"], "unverified", f"cannot open {target} read-only: {exc}", lane)
    try:
        names = {row[0] for row in db.execute(
            "select name from sqlite_master where type='table'")}
        missing = [name for name in CHAT_TABLES if name not in names]
        if missing:
            return report.line(
                item["id"], "drift", f"{target} is missing table(s): {', '.join(missing)}",
                lane, fix,
            )
        count = db.execute(f"select count(*) from {CHAT_TABLES[-1]}").fetchone()[0]
        return report.line(item["id"], "ok", f"{count} messages at {target}", lane)
    except sqlite3.Error as exc:
        return report.line(item["id"], "unverified", f"cannot read {target}: {exc}", lane)
    finally:
        db.close()


def directives_check(item, data, paths):
    """The owner's standing directives agree with every workspace AGENTS.md."""
    import directives

    result = directives.survey(data, paths)
    shape = result["shape"]
    lane = item.get("lane", "owner")
    if shape in ("in-sync", "no-workspace"):
        return report.line(item["id"], "ok", result["detail"], lane)
    if shape in ("all-follow-older", "needs-block"):
        return report.line(item["id"], "behind", result["detail"], "host",
                           "hm apply carries the owner's block into the workspaces")
    if shape == "no-source":
        if pathlib.Path(result["path"]).is_file():
            fix = ("write the owner's rules or choose a sample with "
                   "scripts/setup.py --directives sample:<name>, then run hm apply")
        else:
            fix = ("choose empty or a sample with scripts/setup.py --directives empty "
                   "or --directives sample:<name>, then run hm apply")
        return report.line(item["id"], "drift", result["detail"], lane, fix)
    return report.line(item["id"], "drift", result["detail"], lane, item.get("fix", ""))


def openbot(item, data):
    if item.get("kind") == "chat_store":
        return chat_store(item, data)
    return report.line(item["id"], "info", "unknown OpenBot check", item.get("lane", "owner"))


def _owners(paths, targets):
    """Agent folder names that hold one of these paths."""
    root = pathlib.Path(paths["agents_root"])
    return sorted({path.relative_to(root).parts[0] for path in targets if root in path.parents})


def repo(entry, paths):
    import config

    try:
        target = pathlib.Path(config.render(entry["path"], paths))
    except config.MeFolderUnknown as exc:
        return report.line(
            entry["id"], "unverified", str(exc), "host",
            "run hm from a copy installed in an agent workspace under the agents root",
        )
    scoped = entry.get("scope") == "agent"
    if not target.is_dir():
        if scoped:
            elsewhere = [path for path in config.sibling_targets(entry, paths, target)
                         if (path / ".git").exists()]
            if elsewhere:
                names = _owners(paths, elsewhere)
                more = f" and {len(names) - 1} more" if len(names) > 1 else ""
                return report.line(entry["id"], "ok", f"clone lives in {names[0]}{more}", "host")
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
    home = openbot_dir()
    oauth = home / "openbot-mcp-oauth-v1.json"
    if oauth.is_file():
        try:
            data = json.loads(oauth.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        servers = [str(key).lower() for key in (data.get("servers") or {})]
        if any(wanted in key for key in servers):
            return report.line(entry["id"], "ok", "credential stored", entry.get("lane", "owner"))
    connector = home / "openbot-github-connector-v1.json"
    if wanted == "github" and connector.is_file():
        return report.line(entry["id"], "ok", "connector configured", entry.get("lane", "owner"))
    return report.line(
        entry["id"],
        "missing",
        "no stored credential",
        entry.get("lane", "owner"),
        f"ask the owner to sign in to {wanted} in the app",
    )


def openbot_dir():
    """Where this OpenBot keeps its own state, which the dashboard lives in."""
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        return pathlib.Path(override).expanduser()
    return pathlib.Path("~/.config/OpenBot").expanduser()


def dashboard(item):
    """A report page exists, read from OpenBot's own store.

    The title is matched exactly: a renamed page is drift, not a lucky hit.
    """
    store = openbot_dir() / DASHBOARD_PAGES
    wanted = item.get("title", "")
    lane = item.get("lane", "owner")
    if not store.is_file():
        return report.line(
            item["id"], "unverified", f"no OpenBot dashboard store at {store}", lane,
            "start OpenBot once, then create the report page",
        )
    try:
        data = json.loads(store.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return report.line(item["id"], "unverified", f"cannot read {store}: {exc}", lane)
    rows = data.get("pages") or []
    for row in rows:
        if str(row.get("title", "")) == wanted:
            return report.line(item["id"], "ok", f"page {str(row.get('id', ''))[:8]} present", lane)
    return report.line(
        item["id"], "missing", f"no page titled {wanted!r}", lane, item.get("fix", "")
    )


def dashboard_content(item, data):
    """The HTML report page follows the v2 template and is current.

    The page has no script refresh; its HTML carries the result fingerprint it
    was rendered from, and this check compares that with the last verify
    record. It only reads OpenBot's store and never rewrites the page.
    """
    import dashboard
    import journal

    lane = item.get("lane", "owner")
    fix = item.get("fix", "")
    try:
        dashboard.settings(data)
    except ValueError as exc:
        return report.line(item["id"], "unverified", str(exc), lane, fix)

    store = openbot_dir() / DASHBOARD_PAGES
    if not store.is_file():
        return report.line(
            item["id"], "unverified", f"no OpenBot dashboard store at {store}", lane,
            "start OpenBot once, then create the report page",
        )
    try:
        page_store = json.loads(store.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return report.line(item["id"], "unverified",
                           f"cannot read {store}: {exc}", lane)

    entries = journal.read()
    last = entries[-1] if entries else None
    pages = {
        str(row.get("title", "")): row
        for row in page_store.get("pages") or []
        if isinstance(row, dict)
    }
    page = pages.get(dashboard.TITLE)
    if not page:
        problems = [f"no page titled {dashboard.TITLE!r}"]
    else:
        problems = dashboard.validate_page(str(page.get("html") or ""), last, data)

    if problems:
        return report.line(item["id"], "drift", "; ".join(problems), lane, fix)
    fingerprint = dashboard.result_fingerprint(last)
    detail = f"page result {fingerprint} is current"
    return report.line(item["id"], "ok", detail, lane)


def history(item):
    """The last verify run: how old it is and how many records are kept."""
    import journal

    lane = item.get("lane", "owner")
    entries = journal.read()
    if not entries:
        return report.line(
            item["id"], "missing", "no verify run recorded", lane, item.get("fix", "run hm verify")
        )
    last = entries[-1]
    stamp = str(last.get("recorded_at", ""))
    try:
        moment = datetime.strptime(stamp, STAMP).replace(tzinfo=timezone.utc)
    except ValueError:
        return report.line(item["id"], "unverified", f"unreadable timestamp {stamp!r}", lane)
    age = max(0.0, (datetime.now(timezone.utc) - moment).total_seconds() / 3600)
    detail = f"{len(entries)} records, last {age:.1f}h ago (exit {last.get('exit')})"
    limit = item.get("max_age_hours", 192)
    if age > limit:
        return report.line(
            item["id"], "drift", f"{detail}, over {limit}h", lane, item.get("fix", "")
        )
    return report.line(item["id"], "ok", detail, lane)


def stray_folders(paths, declared, prefix="agent-"):
    """Folders under the agents root that nobody declared.

    A folder OpenBot ships itself is declared in `system_folders` with its
    reason, so an exception is read by a person instead of guessed by a probe.
    """
    known = {entry.get("name") for entry in declared.get("system_folders", []) if entry.get("name")}
    stray, _ = agents(paths, prefix)
    return [f"folder {name} under the agents root is not an agent workspace"
            for name in stray if name not in known]


def run(declared, data, paths):
    """Every declared check plus the configured repos and accounts."""
    import state

    parked = state.disabled(declared, data)
    prefix = data.get("agent_prefix") or "agent-"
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
            lines.append(info(item, paths, prefix))
    for item in declared.get("directives", []):
        if item["id"] not in parked:
            lines.append(directives_check(item, data, paths))
    for item in declared.get("openbot", []):
        if item["id"] not in parked:
            lines.append(openbot(item, data))
    for item in declared.get("dashboard", []):
        if item["id"] not in parked:
            if item.get("kind") == "content":
                lines.append(dashboard_content(item, data))
            else:
                lines.append(dashboard(item))
    for item in declared.get("history", []):
        if item["id"] not in parked:
            lines.append(history(item))
    for entry in data.get("repos", []):
        if entry.get("id") and entry["id"] not in parked:
            lines.append(repo(entry, paths))
    for entry in data.get("accounts", []):
        if entry.get("id") and entry["id"] not in parked:
            lines.append(account(entry))
    return lines
