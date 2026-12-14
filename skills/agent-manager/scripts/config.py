"""Per-host configuration for this skill.

Lives outside the skill folder, so installing a new revision never erases it:

    ~/.config/openbot-skills/<slug>.json, or %APPDATA% on Windows

Every script reads it on each run and stops with a clear message when a value is
missing. Nothing here guesses a path.
"""

import argparse
import json
import os
import pathlib
import sys

SLUG = "agent-manager"


class Parser(argparse.ArgumentParser):
    """Bad usage is a general error (exit 1); exit 2 means setup is required."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")

DEFAULTS = {
    "agents_root": "~/OpenBot/Agents",
    "directives_path": "~/.config/openbot-skills/agent-manager/directives.md",
    "header_note": "Read this file alongside `_my_agent_notes.md`.",
    "role_heading": "# Role Specifics",
    "agent_prefix": "agent-",
    "notes_template": "",
    "chat_db_path": "",
    "chat_agents_table": "projection_agents",
    "chat_threads_table": "projection_threads",
    "chat_messages_table": "projection_thread_messages",
}


class ConfigMissing(Exception):
    pass


def config_root():
    """Where this host keeps skill config.

    %APPDATA% on Windows, then $XDG_CONFIG_HOME, then ~/.config, so a host that
    sets nothing keeps working and a Windows host never gets a POSIX folder.
    """
    if os.name == "nt":
        base = os.environ.get("APPDATA")
        if base:
            return pathlib.Path(base) / "openbot-skills"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return pathlib.Path(xdg) / "openbot-skills"
    return pathlib.Path("~/.config/openbot-skills").expanduser()


def config_path():
    override = os.environ.get("OPENBOT_SKILLS_CONFIG")
    if override:
        return pathlib.Path(override).expanduser()
    return config_root() / f"{SLUG}.json"


def state_path(name):
    """A state file that belongs to this config, not to every config on the host.

    It lives next to the config file, so a host that points OPENBOT_SKILLS_CONFIG
    at a second fleet keeps two separate fingerprints instead of one that keeps
    overwriting the other.
    """
    return config_path().parent / SLUG / "state" / name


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
