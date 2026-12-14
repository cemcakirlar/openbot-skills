"""This skill's own config, one file per host.

It lives outside the skill folder, so a new revision never erases it:

    ~/.config/openbot-skills/host-manager.json

Override the location with OPENBOT_SKILLS_CONFIG. No other skill reads this
file and this module reads no other skill's file.

The config holds intent: what this host must have, which repositories it
follows, which accounts it expects, which checks it has parked, and the declared
version it has accepted. Facts about the machine are probed, never stored here.

Three bootstrap keys do sit here: `host_name`, `hosts_repo` and `hosts_remote`
remember which slug and which clone this host registers into, so a second
`hm register` needs no flags. They are machine-local and never enter a host file.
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
    "host_name": "",
    "hosts_repo": "",
    "hosts_remote": "",
}

KEYS = set(DEFAULTS)
TOKENS = ("agents_root", "shared_root", "me_folder")

unresolved = {}


class ConfigMissing(Exception):
    pass


class MeFolderUnknown(Exception):
    """This run cannot name the agent folder it belongs to."""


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
    return _read_local(config_path())


def _read_local(path):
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


def me_folder(agents_root):
    """The agent folder name of the copy that runs, read from where it sits.

    The config is one file per host, so a path may need to mean "here, in the
    workspace of whichever agent is reading this". The only honest source for
    that is the location of the running copy: every agent installs its own.
    """
    root = pathlib.Path(agents_root).resolve()
    parts = pathlib.Path(__file__).resolve().parts
    root_parts = root.parts
    if len(parts) <= len(root_parts) or parts[:len(root_parts)] != root_parts:
        return None, f"this copy of the skill runs outside {root}, so it cannot name its agent folder"
    if not parts[len(root_parts)].startswith("agent-"):
        return None, f"this copy of the skill runs under {root} but not inside an agent folder"
    return parts[len(root_parts)], ""


def resolve_paths(data):
    """Expand every configured path once, so callers never expand twice."""
    paths = {key: expand(value) for key, value in data["paths"].items()}
    unresolved.clear()
    if paths.get("agents_root"):
        folder, why = me_folder(paths["agents_root"])
        if folder:
            paths["me_folder"] = folder
        else:
            unresolved["me_folder"] = why
    return paths


def render(template, paths):
    """Fill `{shared_root}`, `{me_folder}` and their siblings in a path."""
    try:
        return template.format(**paths)
    except KeyError as exc:
        name = exc.args[0] if exc.args else str(exc)
        if name == "me_folder":
            raise MeFolderUnknown(
                unresolved.get("me_folder") or "{me_folder} has no value in this run"
            )
        raise ConfigMissing(f"unknown placeholder {exc} in {template!r}")


def sibling_targets(entry, paths, target):
    """The same clone path inside the other agent workspaces on this host.

    Only an agent-scoped entry has siblings: a clone one agent keeps is not a
    requirement on the five that do not work on that repository.
    """
    root = paths.get("agents_root")
    folder = paths.get("me_folder")
    if not root or not folder or not pathlib.Path(root).is_dir():
        return []
    rel = pathlib.Path(target).parts[len(pathlib.Path(root).parts):]
    if len(rel) < 2 or rel[0] != folder:
        return []
    out = []
    for child in sorted(pathlib.Path(root).iterdir()):
        if child.name == folder or not child.name.startswith("agent-") or not child.is_dir():
            continue
        out.append(child.joinpath(*rel[1:]))
    return out


def save(values):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
    return path
