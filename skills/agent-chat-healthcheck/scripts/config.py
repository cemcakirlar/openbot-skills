"""Per-host configuration for this skill.

The config file lives outside the skill folder, so installing a new revision
never erases it:

    ~/.config/openbot-skills/<slug>.json

Override the location with OPENBOT_SKILLS_CONFIG. Values are never guessed: a
missing file is reported, not filled in.
"""

import json
import os
import pathlib

SLUG = "agent-chat-healthcheck"

DEFAULTS = {
    "db_path": "~/.config/OpenBot/openbot.db",
    "agents_table": "projection_agents",
    "threads_table": "projection_threads",
    "messages_table": "projection_thread_messages",
}


class ConfigMissing(Exception):
    pass


def config_path():
    override = os.environ.get("OPENBOT_SKILLS_CONFIG")
    if override:
        return pathlib.Path(override).expanduser()
    return pathlib.Path("~/.config/openbot-skills").expanduser() / f"{SLUG}.json"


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
    merged["db_path"] = os.path.expanduser(merged["db_path"])
    return merged


def save(values):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
    return path
