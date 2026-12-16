"""Per-host configuration for openbot-host-on-dokploy.

The config file lives outside the skill folder, in this skill's own folder in
the shared OpenBot config tree:

    <Shared>/openbot-config/skills/openbot-host-on-dokploy/config.json

State, scratch work and the ownership manifest live beside it in that same
skill folder; host-wide files stay under `<Shared>/openbot-config/host/`.
The root resolves from OPENBOT_SKILLS_HOME, OPENBOT_SHARED_DIR, OPENBOT_HOME,
walking up from the working directory and the running script for an OpenBot root
with Agents and Shared, then ~/OpenBot/Shared/openbot-config when it exists.
OPENBOT_SKILLS_CONFIG overrides the file path explicit for tests and
maintenance. The config holds where the panel is, which project on that panel
receives hosts, and which repository carries the Docker template. The panel API
key is never stored here: it is read from DOKPLOY_API_KEY on every call.
"""

import copy
import json
import os
import pathlib

SLUG = "openbot-host-on-dokploy"
CONFIG_HOME_NAME = "openbot-config"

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
        "compose_type": "docker-compose",
    },
}

TEMPLATE_KEYS = ("owner", "repository", "branch", "compose_type")


class ConfigMissing(Exception):
    pass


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


def merge(data):
    """Overlay a partial config object on the defaults."""
    if not isinstance(data, dict):
        raise ConfigMissing("config must hold a JSON object")
    values = copy.deepcopy(DEFAULTS)
    for key, value in data.items():
        if key == "template":
            if not isinstance(value, dict):
                raise ConfigMissing("template must be a JSON object")
            # compose_path is not a config value: create requires it as an argument.
            values["template"].update({k: v for k, v in value.items()
                                       if k in TEMPLATE_KEYS and v is not None})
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
