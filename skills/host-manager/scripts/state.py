"""The declared state: what a fleet-ready host must have.

It ships inside the skill as `state/declared.json`, carries a version, and holds
kinds and thresholds only. Which repositories and accounts a host follows is
intent, so it lives in that host's config, never here.
"""

import json
import pathlib

LANES = {"host", "owner"}
KINDS = {"tool", "path", "disk", "info"}


class StateInvalid(Exception):
    pass


def state_path():
    return pathlib.Path(__file__).resolve().parent.parent / "state" / "declared.json"


def load(path=None):
    target = pathlib.Path(path) if path else state_path()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except OSError as exc:
        raise StateInvalid(f"cannot read {target}: {exc}")
    except ValueError as exc:
        raise StateInvalid(f"{target} is not valid JSON: {exc}")
    if not isinstance(data.get("version"), int):
        raise StateInvalid(f"{target} has no integer version")
    for group, kind in (("tools", "tool"), ("paths", "path"), ("disk", "disk"), ("info", "info")):
        for item in data.get(group, []):
            if not item.get("id"):
                raise StateInvalid(f"{group}: an item has no id")
            if item.get("lane") not in LANES:
                raise StateInvalid(f"{item['id']}: lane must be one of {sorted(LANES)}")
            if kind == "disk" and not isinstance(item.get("min_free_gb"), (int, float)):
                raise StateInvalid(f"{item['id']}: min_free_gb must be a number")
    return data


def ids(data):
    found = set()
    for group in ("tools", "paths", "disk", "info"):
        found.update(item["id"] for item in data.get(group, []))
    return found


def disabled(data, config):
    """Checks parked in the config, as {id: reason}."""
    out = {}
    for entry in config.get("checks_disabled", []):
        if isinstance(entry, str):
            out[entry] = ""
        elif isinstance(entry, dict) and entry.get("id"):
            out[entry["id"]] = entry.get("reason", "")
    return out


def dead_parks(data, config):
    """Parked ids that name nothing, so the park can never take effect."""
    known = ids(data)
    return sorted(park for park in disabled(data, config) if park not in known)
