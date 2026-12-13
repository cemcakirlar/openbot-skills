"""This skill's own config, one file per host.

It lives outside the skill folder, so a new revision never erases it:

    ~/.config/openbot-skills/host-manager.json

Override the location with OPENBOT_SKILLS_CONFIG. No other skill reads this
file and this module reads no other skill's file.

The config holds intent: what this host must have, which repositories it
follows, which accounts it expects, which checks it has parked, and the declared
version it has accepted. Facts about the machine are probed, never stored here.
"""

import json
import os
import pathlib

SLUG = "host-manager"

DEFAULTS = {
    "paths": {
        "agents_root": "~/OpenBot/Agents",
        "shared_root": "~/OpenBot/Shared",
    },
    "repos": [],
    "accounts": [],
    "checks_disabled": [],
    "state_version": 0,
}

KEYS = set(DEFAULTS)


class ConfigMissing(Exception):
    pass


def config_path():
    override = os.environ.get("OPENBOT_SKILLS_CONFIG")
    if override:
        return pathlib.Path(override).expanduser()
    if os.name == "nt" and os.environ.get("APPDATA"):
        return pathlib.Path(os.environ["APPDATA"]) / "openbot-skills" / f"{SLUG}.json"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = pathlib.Path(xdg) if xdg else pathlib.Path("~/.config").expanduser()
    return base / "openbot-skills" / f"{SLUG}.json"


def load():
    """Return the config, or raise ConfigMissing. Never invent a value."""
    path = config_path()
    if not path.is_file():
        raise ConfigMissing(str(path))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ConfigMissing(f"{path} is not valid JSON: {exc}")
    if not isinstance(data, dict):
        raise ConfigMissing(f"{path} must hold a JSON object")
    merged = json.loads(json.dumps(DEFAULTS))
    for key, value in data.items():
        if key in ("paths",) and isinstance(value, dict):
            merged["paths"].update(value)
        else:
            merged[key] = value
    return merged


def unknown_keys(data):
    """Keys this skill does not know. A silently ignored typo is a trap."""
    return sorted(key for key in data if key not in KEYS)


def expand(value):
    return os.path.normpath(os.path.expanduser(str(value)))


def resolve_paths(data):
    """Expand every configured path once, so callers never expand twice."""
    paths = {key: expand(value) for key, value in data["paths"].items()}
    return paths


def render(template, paths):
    """Fill `{shared_root}` and its siblings in a configured path."""
    try:
        return template.format(**paths)
    except KeyError as exc:
        raise ConfigMissing(f"unknown placeholder {exc} in {template!r}")


def save(values):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
    return path
