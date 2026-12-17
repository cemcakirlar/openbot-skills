"""Per-host configuration for this skill.

The config file lives outside the skill folder, in this skill's own folder in
the shared OpenBot config tree:

    <Shared>/openbot-config/skills/hindsight-value-check/config.json

State, scratch work, the ownership manifest and the host's curated golden
question file live beside it in that same skill folder: `state/`, `temp/`,
`manifest.json` and `golden-questions.json`. Host-wide files stay under
`<Shared>/openbot-config/host/`. The root resolves from OPENBOT_SKILLS_HOME,
OPENBOT_SHARED_DIR, OPENBOT_HOME, walking up from the working directory and the
running script for an OpenBot root with Agents and Shared, then
~/OpenBot/Shared/openbot-config when it exists. OPENBOT_SKILLS_CONFIG overrides
the config file path and OPENBOT_SKILLS_STATE overrides the state folder for
tests and maintenance.

Values are never guessed: a missing file is reported, not filled in.
"""

import json
import os
import pathlib
import platform

SLUG = "hindsight-value-check"
CONFIG_HOME_NAME = "openbot-config"

DEFAULTS = {
    "hindsight_url": "http://hindsight:8888",
    "host_record": "",
    "openbot_db": "~/.config/OpenBot/openbot.db",
    "opencode_db": "~/.local/share/opencode/opencode.db",
    "grok_sessions": "~/.grok/sessions",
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
    """Per-skill scratch folder; create a run subfolder here and remove it when done."""
    return skill_root() / "temp"


def golden_path():
    """The host's curated golden question file, never inside the skill folder."""
    return skill_root() / "golden-questions.json"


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
        "owned": ["config.json", "golden-questions.json", "state", "temp"],
        "shared_refs": list(shared_refs),
        "routine_patterns": [SLUG],
    }
    path = manifest_path()
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def read_raw(path=None):
    """Return the stored JSON object, or an empty dict when no file exists."""
    path = pathlib.Path(path) if path else config_path()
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
        if value not in (None, ""):
            values[key] = value
    return values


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
    """The OpenBot chat store: env override, host record, then config path."""
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        return str(pathlib.Path(override).expanduser() / "openbot.db")
    recorded = record_openbot_config(values)
    if recorded:
        return str(pathlib.Path(recorded).expanduser() / "openbot.db")
    return os.path.expanduser(str((values or {}).get("openbot_db") or ""))


def load():
    """Return the merged config, or raise ConfigMissing. Never invent a value."""
    path = config_path()
    if not path.is_file():
        raise ConfigMissing(str(path))
    values = merge(read_raw(path))
    if not str(values.get("hindsight_url") or "").strip():
        raise ConfigMissing("hindsight_url is empty in config.json")
    return values


def save(values):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
    return path
