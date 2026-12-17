"""Per-host configuration for this skill.

Lives outside the skill folder, in this skill's own folder inside the shared
OpenBot config tree:

    <Shared>/openbot-config/skills/<slug>/config.json

State lives in `state/` and scratch work in `temp/` beside it; `manifest.json`
there lists what setup owns. Host-wide files stay under
`<Shared>/openbot-config/host/` and are never owned by one skill. ``<Shared>``
is the host's Shared folder, found next to its Agents folder. The resolver
order is OPENBOT_SKILLS_HOME (the openbot-config root itself),
OPENBOT_SHARED_DIR, OPENBOT_HOME, walking up from the working directory and
the running script to an OpenBot root with Agents and Shared, then
~/OpenBot/Shared/openbot-config when that folder exists. An ambiguous or
missing root is reported, never guessed. OPENBOT_SKILLS_CONFIG overrides the
config file path explicit for tests and maintenance.

Every script reads it on each run and stops with a clear message when a value is
missing. Nothing here guesses a path.
"""

import argparse
import json
import os
import pathlib
import platform
import sys

SLUG = "agent-manager"
CONFIG_HOME_NAME = "openbot-config"


class Parser(argparse.ArgumentParser):
    """Bad usage is a general error (exit 1); exit 2 means setup is required."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")

DEFAULTS = {
    "agents_root": "~/OpenBot/Agents",
    "directives_path": "",
    "role_heading": "# Role Specifics",
    "agent_prefix": "agent-",
    "notes_template": "",
    "host_record": "",
    "chat_db_path": "",
    "chat_agents_table": "projection_agents",
    "chat_threads_table": "projection_threads",
    "chat_messages_table": "projection_thread_messages",
    "chat_routines_table": "projection_agent_routines",
    "chat_routine_triggers_table": "projection_routine_triggers",
    "chat_routine_webhooks_table": "projection_routine_webhooks",
}


class ConfigMissing(Exception):
    pass


def _openbot_root(start):
    """Nearest parent that carries both Agents and Shared folders."""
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
    """This skill's state folder under the shared config root."""
    override = os.environ.get("OPENBOT_SKILLS_STATE")
    if override:
        return pathlib.Path(override).expanduser()
    return skill_root() / "state"


def state_path(name):
    """A state file that belongs to this config's shared tree."""
    return state_dir() / name


def temp_root():
    """Per-skill scratch folder; callers create and remove a run subfolder."""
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


def default_openbot_dir(system=None):
    """The OS default OpenBot data folder, used only when no record names one."""
    home = pathlib.Path.home()
    name = system or platform.system()
    if name == "Darwin":
        return home / "Library" / "Application Support" / "OpenBot"
    if name == "Windows":
        return home / "AppData" / "Roaming" / "OpenBot"
    return home / ".config" / "OpenBot"


def record_openbot_config(values):
    """paths.openbot_config from this host's record file, or empty."""
    record = str((values or {}).get("host_record") or "").strip()
    if not record:
        return ""
    path = pathlib.Path(os.path.expanduser(record))
    if not path.is_file():
        return ""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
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
    return os.path.expanduser(value.strip())


def openbot_db_path(values):
    """The chat store file: env override, host record, then configured path."""
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        return str(pathlib.Path(override).expanduser() / "openbot.db")
    recorded = record_openbot_config(values)
    if recorded:
        return str(pathlib.Path(recorded).expanduser() / "openbot.db")
    return str((values or {}).get("chat_db_path") or "")


def load():
    path = config_path()
    if not path.is_file():
        raise ConfigMissing(str(path))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ConfigMissing(f"{path} is not valid JSON: {exc}")
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in data.items() if v})
    if not merged.get("directives_path"):
        merged["directives_path"] = default_directives_path()
    for key in ("agents_root", "directives_path", "notes_template", "host_record",
                "chat_db_path"):
        if merged.get(key):
            merged[key] = os.path.expanduser(merged[key])
    merged["chat_db_path"] = openbot_db_path(merged)
    return merged


def save(values):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
    return path


def require():
    """Load the config or return None, with the one message a reader can act on."""
    try:
        return load()
    except ConfigMissing as exc:
        print(f"not configured ({exc}); run scripts/setup.py once")
        return None
