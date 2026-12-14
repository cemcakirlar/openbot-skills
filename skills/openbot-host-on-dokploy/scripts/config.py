"""Per-host configuration for openbot-host-on-dokploy.

The config file lives outside the skill folder, so installing a new revision
never erases it:

    ~/.config/openbot-skills/openbot-host-on-dokploy.json
    %APPDATA% on Windows

Override the location with OPENBOT_SKILLS_CONFIG. The config holds where the
panel is, which project on that panel receives hosts, and which repository
carries the Docker template. The panel API key is never stored here: it is read
from DOKPLOY_API_KEY on every call.
"""

import copy
import json
import os
import pathlib

SLUG = "openbot-host-on-dokploy"

DEFAULTS = {
    "panel_url": "",
    "project": "",
    "environment": "",
    "provider": "",
    "service_name": "openbot",
    "container_work_dir": "/data",
    "template": {
        "owner": "",
        "repository": "",
        "branch": "main",
        "compose_path": "./docker/docker-compose.yml",
        "compose_type": "docker-compose",
    },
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


def merge(data):
    """Overlay a partial config object on the defaults."""
    if not isinstance(data, dict):
        raise ConfigMissing("config must hold a JSON object")
    values = copy.deepcopy(DEFAULTS)
    for key, value in data.items():
        if key == "template":
            if not isinstance(value, dict):
                raise ConfigMissing("template must be a JSON object")
            values["template"].update({k: v for k, v in value.items() if v is not None})
        elif value is not None:
            values[key] = value
    return values


def read_raw(path=None):
    path = path or config_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ConfigMissing(f"{path} is not valid JSON: {exc}")
    if not isinstance(data, dict):
        raise ConfigMissing(f"{path} must hold a JSON object")
    return data


def load():
    """Return the complete config, or raise ConfigMissing. Never invent a value."""
    path = config_path()
    if not path.is_file():
        raise ConfigMissing(f"{path} does not exist")
    values = merge(read_raw(path))
    env_panel = os.environ.get("DOKPLOY_PANEL", "").strip()
    if env_panel:
        values["panel_url"] = env_panel
    env_project = os.environ.get("HOSTCTL_PROJECT", "").strip()
    if env_project:
        values["project"] = env_project
    missing = []
    if not str(values.get("panel_url", "")).strip():
        missing.append("panel_url")
    if not str(values.get("project", "")).strip():
        missing.append("project")
    template = values["template"]
    if not str(template.get("owner", "")).strip():
        missing.append("template.owner")
    if not str(template.get("repository", "")).strip():
        missing.append("template.repository")
    if not str(template.get("branch", "")).strip():
        missing.append("template.branch")
    if not str(template.get("compose_path", "")).strip():
        missing.append("template.compose_path")
    if not str(values.get("container_work_dir", "")).strip():
        missing.append("container_work_dir")
    if missing:
        raise ConfigMissing(f"{path} is missing: {', '.join(missing)}")
    values["panel_url"] = str(values["panel_url"]).strip().rstrip("/")
    values["project"] = str(values["project"]).strip()
    values["service_name"] = str(values.get("service_name") or "openbot").strip()
    values["container_work_dir"] = str(values["container_work_dir"]).strip().rstrip("/") or "/"
    return values


def save(values):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
    return path
