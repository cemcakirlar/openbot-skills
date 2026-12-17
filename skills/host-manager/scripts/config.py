"""This skill's own config, one file per host.

It lives outside the skill folder, in this skill's own folder inside the shared
OpenBot config tree:

    <Shared>/openbot-config/skills/host-manager/config.json

State lives in `state/` and scratch work in `temp/` beside it; `manifest.json`
there lists what setup owns. Host-wide files stay under
`<Shared>/openbot-config/host/` and are never owned by one skill. The root
resolves from OPENBOT_SKILLS_HOME, OPENBOT_SHARED_DIR, OPENBOT_HOME,
walking up from the working directory and the running script for an OpenBot root
with Agents and Shared, then ~/OpenBot/Shared/openbot-config when it exists.
OPENBOT_SKILLS_CONFIG overrides the config file path explicit for tests and
maintenance; OPENBOT_SKILLS_STATE overrides the state folder. No other skill
reads this file and this module reads no other skill's file.

The config holds intent: what this host must have, which repositories it
follows, which accounts it expects, which checks it has parked, and the declared
version it has accepted. Facts about the machine are probed, never stored here.

A few host files sit beside it as config keys: `directives_path` (the owner's
standing directives, carried into every workspace; empty means
host/directives.md), `chat_db_path` (the OpenBot chat store, empty means the
store inside the OpenBot config folder), `header_note` and `role_heading` (how a
workspace `AGENTS.md` is framed), `agent_prefix` (which folders under the
agents root are agent workspaces) and `agent_email_pattern` (the owner's email
form for agent commits, with `{agent}` and `{host}` placeholders).

Three bootstrap keys do sit here: `host_name`, `hosts_repo` and `hosts_remote`
remember which slug and which clone this host registers into, so a second
`hm register` needs no flags. They are machine-local and never enter a host file.

`runtime` is declared intent: `docker` or `native`. Empty means the operating
system default, `docker` on Linux and `native` elsewhere.
"""

import argparse
import json
import os
import pathlib
import platform
import sys

SLUG = "host-manager"
CONFIG_HOME_NAME = "openbot-config"


class Parser(argparse.ArgumentParser):
    """Bad usage is a general error (exit 1); exit 2 means setup is required."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")

DEFAULTS = {
    "paths": {
        "agents_root": "~/OpenBot/Agents",
        "shared_root": "~/OpenBot/Shared",
        "openbot_config": "",
    },
    "repos": [],
    "accounts": [],
    "checks_disabled": [],
    "state_version": 0,
    "directives_path": "",
    "header_note": "Read this file alongside `_my_agent_notes.md`.",
    "role_heading": "# Role Specifics",
    "agent_prefix": "agent-",
    "agent_email_pattern": "",
    "chat_db_path": "",
    "dashboard_timezone": "Europe/Istanbul",
    "dashboard_runs": 12,
    "runtime": "",
    "host_name": "",
    "hosts_repo": "",
    "hosts_remote": "",
}

KEYS = set(DEFAULTS)
TOKENS = ("agents_root", "shared_root", "me_folder")
IDENTITY_TOKENS = ("agent", "host")
PATH_KEYS = ("directives_path", "chat_db_path")

OS_CODES = {"Linux": "linux", "Darwin": "macos", "Windows": "windows"}
RUNTIMES = ("docker", "native")

unresolved = {}


def machine_os(system=None):
    """The schema code for this machine's operating system, or empty if unknown."""
    return OS_CODES.get(system or platform.system(), "")


def default_runtime(os_code):
    """Docker on Linux, native everywhere else unless the config says otherwise."""
    return "docker" if os_code == "linux" else "native"


def default_openbot_dir(system=None):
    """The OS default OpenBot data folder, used only when no record names one."""
    home = pathlib.Path.home()
    name = system or platform.system()
    if name == "Darwin":
        return home / "Library" / "Application Support" / "OpenBot"
    if name == "Windows":
        return home / "AppData" / "Roaming" / "OpenBot"
    return home / ".config" / "OpenBot"


def _load_quiet():
    try:
        return _read_local(config_path())
    except ConfigMissing:
        return None


def host_record_path(data=None):
    """This host's host.json in the hosts repository clone, or None."""
    if data is None:
        data = _load_quiet()
    if not isinstance(data, dict):
        return None
    host = str(data.get("host_name") or "").strip()
    if not host:
        return None
    raw_paths = data.get("paths") if isinstance(data.get("paths"), dict) else {}
    paths = {key: expand(value) for key, value in raw_paths.items()
             if isinstance(value, str) and value}
    raw_repo = str(data.get("hosts_repo") or "").strip()
    try:
        if raw_repo:
            repo = pathlib.Path(render(raw_repo, paths))
        else:
            shared = paths.get("shared_root")
            if not shared:
                return None
            repo = pathlib.Path(shared) / "openbot-hosts"
    except (ConfigMissing, MeFolderUnknown, KeyError):
        return None
    return repo / "hosts" / host / "host.json"


def record_openbot_config(data=None):
    """paths.openbot_config from this host's record, or empty when absent."""
    record = host_record_path(data)
    if not record or not record.is_file():
        return ""
    try:
        document = json.loads(record.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(document, dict):
        return ""
    paths = document.get("paths")
    if not isinstance(paths, dict):
        return ""
    value = paths.get("openbot_config")
    if not isinstance(value, str) or not value.strip():
        return ""
    return expand(value.strip())


def openbot_dir(data=None):
    """OpenBot's own data folder: env override, host record, own config, OS default."""
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        return pathlib.Path(override).expanduser()
    if data is None:
        data = _load_quiet()
    if isinstance(data, dict):
        recorded = record_openbot_config(data)
        if recorded:
            return pathlib.Path(recorded).expanduser()
        own = data.get("paths") if isinstance(data.get("paths"), dict) else {}
        value = own.get("openbot_config")
        if isinstance(value, str) and value.strip():
            return pathlib.Path(expand(value.strip())).expanduser()
    return default_openbot_dir()


def chat_store_path(data):
    """The chat store file: env override, host record, configured path, OS default."""
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        return pathlib.Path(override).expanduser() / "openbot.db"
    recorded = record_openbot_config(data)
    if recorded:
        return pathlib.Path(recorded).expanduser() / "openbot.db"
    own = data.get("paths") if isinstance(data.get("paths"), dict) else {}
    value = own.get("openbot_config")
    if isinstance(value, str) and value.strip():
        return pathlib.Path(expand(value.strip())).expanduser() / "openbot.db"
    if data.get("chat_db_path"):
        return pathlib.Path(expand(data["chat_db_path"]))
    return openbot_dir(data) / "openbot.db"


class ConfigMissing(Exception):
    pass


class MeFolderUnknown(Exception):
    """This run cannot name the agent folder it belongs to."""


def _openbot_root(start):
    try:
        current = pathlib.Path(start).resolve()
    except OSError:
        return None
    for folder in (current, *current.parents):
        if (folder / "Agents").is_dir() and (folder / "Shared").is_dir():
            return folder
    return None


def _config_candidates():
    out = []
    shared = os.environ.get("OPENBOT_SHARED_DIR")
    if shared:
        out.append(pathlib.Path(shared).expanduser() / CONFIG_HOME_NAME)
    openbot_home = os.environ.get("OPENBOT_HOME")
    if openbot_home:
        out.append(pathlib.Path(openbot_home).expanduser() / "Shared" / CONFIG_HOME_NAME)
    for start in (pathlib.Path.cwd(), pathlib.Path(__file__).resolve().parent):
        root = _openbot_root(start)
        if root:
            out.append(root / "Shared" / CONFIG_HOME_NAME)
    home = pathlib.Path.home()
    fallback = home / "OpenBot" / "Shared" / CONFIG_HOME_NAME
    if fallback.exists() or ((home / "OpenBot" / "Agents").is_dir()
                             and (home / "OpenBot" / "Shared").is_dir()):
        out.append(fallback)
    unique = []
    seen = set()
    for path in out:
        key = str(path.resolve())
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def config_home():
    """The shared openbot-config root for this host."""
    override = os.environ.get("OPENBOT_SKILLS_HOME")
    if override:
        return pathlib.Path(override).expanduser()
    candidates = _config_candidates()
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise ConfigMissing(
            "no OpenBot root found with Agents and Shared folders; "
            "run scripts/setup.py --shared-root <Shared path>"
        )
    listing = ", ".join(str(path) for path in candidates)
    raise ConfigMissing(
        f"more than one OpenBot Shared folder found ({listing}); "
        "run scripts/setup.py --shared-root <Shared path>"
    )


def skill_root():
    """This skill's own folder under the shared openbot-config root."""
    return config_home() / "skills" / SLUG


def host_dir():
    """Host-wide data shared by every skill; never owned by one skill."""
    return config_home() / "host"


def config_path():
    override = os.environ.get("OPENBOT_SKILLS_CONFIG")
    if override:
        return pathlib.Path(override).expanduser()
    return skill_root() / "config.json"


def state_dir():
    override = os.environ.get("OPENBOT_SKILLS_STATE")
    if override:
        return pathlib.Path(override).expanduser()
    return skill_root() / "state"


def temp_root():
    return skill_root() / "temp"


def manifest_path():
    return skill_root() / "manifest.json"


def write_manifest(shared_refs=()):
    """Record what setup owns so uninstall needs no guessing."""
    from datetime import datetime, timezone
    root = skill_root()
    root.mkdir(parents=True, exist_ok=True)
    data = {
        "schema_version": 1,
        "slug": SLUG,
        "registered_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "owned": ["config.json", "state", "temp"],
        "shared_refs": list(shared_refs),
        "routine_patterns": [SLUG],
    }
    path = manifest_path()
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def default_directives_path():
    return str(host_dir() / "directives.md")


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
    if not merged.get("directives_path"):
        merged["directives_path"] = default_directives_path()
    for key in PATH_KEYS:
        if merged.get(key):
            merged[key] = os.path.expanduser(str(merged[key]))
    return merged


def unknown_keys(data):
    """Keys this skill does not know. A silently ignored typo is a trap."""
    return sorted(key for key in data if key not in KEYS)


def expand(value):
    return os.path.normpath(os.path.expanduser(str(value)))


def me_folder(agents_root, prefix="agent-"):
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
    if not parts[len(root_parts)].startswith(prefix):
        return None, f"this copy of the skill runs under {root} but not inside an agent folder"
    return parts[len(root_parts)], ""


def resolve_paths(data):
    """Expand every configured path once, so callers never expand twice."""
    paths = {key: expand(value) for key, value in data["paths"].items()}
    unresolved.clear()
    if paths.get("agents_root"):
        folder, why = me_folder(paths["agents_root"], data.get("agent_prefix") or "agent-")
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


def require():
    """Load the config or return None, with the one message a reader can act on."""
    try:
        return load()
    except ConfigMissing as exc:
        print(f"not configured ({exc}); run scripts/setup.py once")
        return None


def save(values):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
    return path
