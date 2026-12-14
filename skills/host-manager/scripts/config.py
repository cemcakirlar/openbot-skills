"""This skill's own config, one file per host.

It lives outside the skill folder, so a new revision never erases it:

    ~/.config/openbot-skills/host-manager.json

Override the location with OPENBOT_SKILLS_CONFIG. No other skill reads this
file and this module reads no other skill's file.

A host may also be declared in a tracked repository, one folder per machine:

    openbot-hosts/hosts/<name>/host.json

`hm provision` writes a small pointer beside the local config, so a machine can
say which repository and which host folder it belongs to. When that pointer
exists the tracked file is the source and the local file is not read at all.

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
    tracked = tracked_host()
    if tracked:
        path, data = tracked
        return validate_host(data, path)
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


def pointer_path():
    """Where a provisioned host records the repository and folder it belongs to."""
    override = os.environ.get("OPENBOT_SKILLS_POINTER")
    if override:
        return pathlib.Path(override).expanduser()
    return config_path().with_suffix(".host")


def pointer():
    """The pointer as a dict, or None when this host was not provisioned."""
    path = pointer_path()
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ConfigMissing(f"{path} is not valid JSON: {exc}")
    if not isinstance(data, dict) or not data.get("repo") or not data.get("host"):
        raise ConfigMissing(f"{path} needs both repo and host")
    return {"repo": expand(data["repo"]), "host": str(data["host"])}


def save_pointer(repo, host):
    path = pointer_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    absolute = str(pathlib.Path(expand(repo)).resolve())
    path.write_text(json.dumps({"repo": absolute, "host": host}, indent=2) + "\n",
                    encoding="utf-8")
    return path


def tracked_host():
    """The tracked host file and its parsed JSON, or None. Pointer beats env."""
    pointer_data = pointer()
    if pointer_data:
        repo, name = pointer_data["repo"], pointer_data["host"]
    else:
        repo = os.environ.get("OPENBOT_HOSTS")
        name = os.environ.get("OPENBOT_HOST") or hostname()
        if not repo:
            return None
        repo = expand(repo)
    path = pathlib.Path(repo) / "hosts" / name / "host.json"
    if not path.is_file():
        raise ConfigMissing(f"{path} is named by {pointer_path()} but does not exist")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ConfigMissing(f"{path} is not valid JSON: {exc}")
    if not isinstance(data, dict):
        raise ConfigMissing(f"{path} must hold a JSON object")
    return path, data


def hostname():
    """This machine's host slug: lowercase, no domain, dashes for anything odd."""
    import re
    import socket

    raw = (os.environ.get("HOST_SLUG") or socket.gethostname() or "").split(".")[0].lower()
    slug = re.sub(r"[^a-z0-9-]+", "-", raw).strip("-")
    return slug or "localhost"


HOST_KEYS = KEYS | {"schema", "host"}


def validate_host(data, path):
    """Check one tracked host file and return it shaped like a config.

    A file that reaches a machine unread is worse than no file, so every failure
    names the file and the field rather than the value.
    """
    where = str(path)

    def fail(message):
        raise ConfigMissing(f"{where}: {message}")

    for key in sorted(key for key in data if key not in HOST_KEYS):
        fail(f"unknown key {key!r}")
    for key in ("schema", "host", "paths", "repos", "accounts", "checks_disabled"):
        if key not in data:
            fail(f"missing key {key!r}")
    if data.get("schema") != 1:
        fail(f"schema must be 1, not {data.get('schema')!r}")
    number = data.get("host")
    if not isinstance(number, str) or not number:
        fail("host must be a slug")
    folder = pathlib.Path(where).parent.name
    if number != folder:
        fail(f"host says {number!r} but the folder is {folder!r}")
    if not isinstance(data.get("paths"), dict):
        fail("paths must be an object")
    for key in ("agents_root", "shared_root"):
        if not str(data["paths"].get(key) or "").strip():
            fail(f"paths.{key} is empty")
    for key in data["paths"]:
        if key not in DEFAULTS["paths"]:
            fail(f"unknown path key {key!r}")

    if not isinstance(data.get("repos"), list):
        fail("repos must be a list")
    seen = set()
    for entry in data["repos"]:
        if not isinstance(entry, dict):
            fail("a repo entry must be an object")
        for field in ("id", "path", "remote"):
            if not str(entry.get(field) or "").strip():
                fail(f"a repo has no {field}")
        for field in entry:
            if field not in ("id", "path", "remote", "scope"):
                fail(f"repo {entry['id']}: unknown key {field!r}")
        if entry["id"] in seen:
            fail(f"duplicate repo id {entry['id']!r}")
        seen.add(entry["id"])
        scope = entry.get("scope", "host")
        if scope not in ("host", "agent"):
            fail(f"repo {entry['id']}: scope {scope!r} is not host or agent")
        if scope == "agent" and "{me_folder}" not in str(entry["path"]):
            fail(f"repo {entry['id']}: an agent-scoped repo needs {{me_folder}} in its path")
        for name in _tokens(str(entry["path"])):
            if name not in TOKENS:
                fail(f"repo {entry['id']}: path fills {{{name}}}, which is not a token")

    if not isinstance(data.get("accounts"), list):
        fail("accounts must be a list")
    for entry in data["accounts"]:
        if not isinstance(entry, dict):
            fail("an account entry must be an object")
        for field in ("id", "match"):
            if not str(entry.get(field) or "").strip():
                fail(f"an account has no {field}")
        if entry.get("lane", "owner") not in ("owner", "host"):
            fail(f"account {entry['id']}: lane must be owner or host")

    if not isinstance(data.get("checks_disabled"), list):
        fail("checks_disabled must be a list")
    for entry in data["checks_disabled"]:
        if not isinstance(entry, dict):
            fail("a parked check must be an object")
        for field in ("id", "reason"):
            if not str(entry.get(field) or "").strip():
                fail(f"a parked check has no {field}")

    if not isinstance(data.get("state_version"), int) or data["state_version"] < 0:
        fail("state_version must be a whole number, 0 or more")

    merged = json.loads(json.dumps(DEFAULTS))
    merged["paths"].update(data["paths"])
    for key in ("repos", "accounts", "checks_disabled"):
        merged[key] = data[key]
    merged["state_version"] = data["state_version"]
    return merged


def _tokens(text):
    import re

    return re.findall(r"\{(\w+)\}", text)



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
