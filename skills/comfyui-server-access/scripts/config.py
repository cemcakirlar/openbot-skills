"""Per-host configuration for this skill.

The config file lives outside the skill folder, in this skill's own folder in
the shared OpenBot config tree:

    <Shared>/openbot-config/skills/comfyui-server-access/config.json

State and scratch work sit beside it in that same skill folder, and the
manifest that lists what setup owns is `manifest.json` there. Host-wide files
stay under `<Shared>/openbot-config/host/`. The root resolves from
OPENBOT_SKILLS_HOME, OPENBOT_SHARED_DIR, OPENBOT_HOME, walking up from the
working directory and the running script for an OpenBot root with Agents and
Shared, then ~/OpenBot/Shared/openbot-config when it exists.
OPENBOT_SKILLS_CONFIG overrides the config file path and OPENBOT_SKILLS_STATE
overrides the state folder for tests and maintenance.

The config holds named ComfyUI server targets and their base URLs. Header values
that are secrets never live here: `headers_from_keys` maps a header name to the
name of an environment variable the caller sets for the single command that
needs it.
"""

import json
import os
import pathlib
import urllib.parse

SLUG = "comfyui-server-access"
CONFIG_HOME_NAME = "openbot-config"

DEFAULTS = {
    "default_target": "",
    "targets": {},
    "http_timeout": 10,
    "run_timeout": 600,
    "out_dir": "",
}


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


def normalise_url(value):
    """Return a clean base URL, or empty when the value is not one."""
    url = (value or "").strip().rstrip("/")
    if not url:
        return ""
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return ""
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    if parsed.query or parsed.fragment or parsed.username or parsed.password:
        return ""
    return url


def read_raw(path=None):
    """Return the stored JSON object, or an empty dict when no file exists."""
    path = path or config_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ConfigMissing(f"{path} is not valid JSON: {exc}")
    if not isinstance(data, dict):
        raise ConfigMissing(f"{path} must hold a JSON object")
    return data


def merge(data):
    values = json.loads(json.dumps(DEFAULTS))
    for key, value in (data or {}).items():
        values[key] = value
    if not isinstance(values.get("targets"), dict):
        values["targets"] = {}
    return values


def load():
    """Return the merged config, or raise ConfigMissing. Never invent a value."""
    values = merge(read_raw())
    if not values["targets"]:
        raise ConfigMissing("no ComfyUI server target configured")
    return values


def save(values):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
    return path
