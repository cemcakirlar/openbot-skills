"""The verify record: one JSON line per run, kept on this host.

verify never changes the host. It does record what it saw, so a dashboard, a
routine or the owner can read the last answer without running the probe again.

    ~/.local/state/openbot-skills/host-manager/history.jsonl

Override the folder with OPENBOT_SKILLS_STATE. One record is the `--json`
payload plus `recorded_at` and `host`, so the file and the command answer with
the same shape. The file is append-only and keeps the last MAX_RECORDS lines.

The history lives outside the skill folder on purpose: a new revision replaces
that folder, and a record of last week must survive an update.
"""

import json
import os
import pathlib
import socket
from datetime import datetime, timezone

SLUG = "host-manager"
FILE = "history.jsonl"
MAX_RECORDS = 200


def state_dir():
    override = os.environ.get("OPENBOT_SKILLS_STATE")
    if override:
        return pathlib.Path(override).expanduser()
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return pathlib.Path(os.environ["LOCALAPPDATA"]) / "openbot-skills" / SLUG
    xdg = os.environ.get("XDG_STATE_HOME")
    base = pathlib.Path(xdg) if xdg else pathlib.Path("~/.local/state").expanduser()
    return base / "openbot-skills" / SLUG


def path():
    return state_dir() / FILE


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def record(payload, host=None, recorded_at=None):
    """The payload of `verify --json`, plus who ran it and when."""
    entry = {"recorded_at": recorded_at or now(), "host": host or socket.gethostname()}
    entry.update(payload)
    return entry


def append(payload, host=None, recorded_at=None):
    """Append one record, then drop the oldest lines past MAX_RECORDS."""
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    entry = record(payload, host=host, recorded_at=recorded_at)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=False) + "\n")
    _trim(target)
    return entry, target


def _trim(target):
    lines = target.read_text(encoding="utf-8").splitlines()
    lines = [line for line in lines if line.strip()]
    if len(lines) <= MAX_RECORDS:
        return
    keep = lines[-MAX_RECORDS:]
    temp = target.with_suffix(".tmp")
    temp.write_text("\n".join(keep) + "\n", encoding="utf-8")
    os.replace(temp, target)


def read(limit=None):
    """The records on disk, oldest first. A broken line is skipped, not fatal."""
    target = path()
    if not target.is_file():
        return []
    entries = []
    for line in target.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entries.append(json.loads(line))
        except ValueError:
            continue
    if limit:
        return entries[-limit:]
    return entries


def last():
    entries = read(limit=1)
    return entries[0] if entries else None
