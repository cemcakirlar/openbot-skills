"""Per-host configuration for this skill.

The config file lives outside the skill folder, so installing a new revision
never erases it:

    ~/.config/openbot-skills/dokploy-resource-setup.json, or %APPDATA% on Windows

Override the location with OPENBOT_SKILLS_CONFIG. The panel address is the only
value stored here; the API key lives in the OpenBot vault as DOKPLOY_API_KEY
and reaches the command through the environment on every call.
"""

import json
import os
import pathlib

SLUG = "dokploy-resource-setup"

DEFAULTS = {
    "panel_url": "",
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


def load():
    """Return the config with the panel address resolved, or raise."""
    path = config_path()
    values = dict(DEFAULTS)
    if path.is_file():
        try:
            values.update({k: v for k, v in json.loads(
                path.read_text(encoding="utf-8")).items() if v})
        except ValueError as exc:
            raise ConfigMissing(f"{path} is not valid JSON: {exc}")
    env = os.environ.get("DOKPLOY_URL")
    if env:
        values["panel_url"] = env
    values["panel_url"] = values["panel_url"].rstrip("/")
    if not values["panel_url"]:
        raise ConfigMissing(str(path))
    return values


def save(values):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
    return path
