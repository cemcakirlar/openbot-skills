"""Per-host configuration for this skill.

Lives outside the skill folder, inside the shared OpenBot config tree:

    <Shared>/openbot-config/config/<slug>.json

``<Shared>`` is the host's Shared folder, found next to its Agents folder.
The resolver order is OPENBOT_SKILLS_HOME (the openbot-config root itself),
OPENBOT_SHARED_DIR, OPENBOT_HOME, walking up from the working directory and
the running script to an OpenBot root with Agents and Shared, then
~/OpenBot/Shared/openbot-config when that folder exists. An ambiguous or
missing root is reported, never guessed. OPENBOT_SKILLS_CONFIG overrides the
config file path explicit for tests and maintenance. State files live in
<root>/state/<slug>/ and temporary work in <root>/temp/<slug>/.

Every script reads it on each run and stops with a clear message when a value is
missing. Nothing here guesses a path.
"""

import argparse
import json
import os
import pathlib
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


def config_path():
    override = os.environ.get("OPENBOT_SKILLS_CONFIG")
    if override:
        return pathlib.Path(override).expanduser()
    return config_home() / "config" / f"{SLUG}.json"


def state_dir():
    """This skill's state folder under the shared config root."""
    override = os.environ.get("OPENBOT_SKILLS_STATE")
    if override:
        return pathlib.Path(override).expanduser()
    return config_home() / "state" / SLUG


def state_path(name):
    """A state file that belongs to this config's shared tree."""
    return state_dir() / name


def temp_root():
    """Per-skill scratch folder; callers create and remove a run subfolder."""
    return config_home() / "temp" / SLUG


def default_directives_path():
    return str(config_home() / "directives.md")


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
    for key in ("agents_root", "directives_path", "notes_template", "chat_db_path"):
        if merged.get(key):
            merged[key] = os.path.expanduser(merged[key])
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
