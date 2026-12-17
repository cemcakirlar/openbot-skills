#!/usr/bin/env python3
"""Find this host's agent workspaces and chat store and write the skill's config.

Probe first, ask second. The agents folder is probed from the operating system
and asked about only when the probe is ambiguous. The transcript healthcheck
also needs the local OpenBot chat database (`openbot.db`); setup probes the
usual store locations and asks for `--db` only when none works.

    python3 scripts/setup.py                       # probe and write config
    python3 scripts/setup.py --shared-root PATH    # answer the ASK line for Shared
    python3 scripts/setup.py --agents-root PATH    # answer the ASK line
    python3 scripts/setup.py --db PATH             # point at openbot.db
    python3 scripts/setup.py --host-record PATH    # this host's host.json record
    python3 scripts/setup.py --json                # machine-readable result

The config is written to
<Shared>/openbot-config/skills/agent-manager/config.json; state and temporary
work live beside it in that same skill folder, with the ownership manifest in
`manifest.json`. Nothing is written under per-user config or state folders.

Exit 0 configured, 2 one answer needed from the owner, 1 error or bad usage.
"""

import argparse
import json
import os
import pathlib
import platform
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import fleet  # noqa: E402

SKILL_DIR = pathlib.Path(__file__).resolve().parent.parent
ROUTINES = SKILL_DIR / "references" / "routines"


def candidates():
    out = []
    env = os.environ.get("OPENBOT_AGENTS_ROOT")
    if env:
        out.append(os.path.expanduser(env))
    home = pathlib.Path.home()
    system = platform.system().lower()
    roots = [home / "OpenBot/Agents"]
    if system == "windows":
        profile = os.environ.get("USERPROFILE")
        if profile:
            roots.insert(0, pathlib.Path(profile) / "OpenBot/Agents")
        roots.append(home / "openbot/agents")
    else:
        roots.append(home / "openbot/agents")
        roots.append(home / "OpenBot/agents")
    openbot_home = os.environ.get("OPENBOT_HOME")
    if openbot_home:
        roots.append(pathlib.Path(openbot_home) / "Agents")
    for root in roots:
        out.append(str(root))
    for pattern in ("OpenBot/Agents", "openbot/agents", "*/Agents"):
        out.extend(sorted(str(p) for p in home.glob(pattern)))
    unique = []
    for path in out:
        if path not in unique:
            unique.append(path)
    return unique


def count_agents(root):
    try:
        return sum(1 for child in pathlib.Path(root).iterdir()
                   if child.is_dir() and child.name.startswith("agent-"))
    except OSError:
        return 0


def inspect(path):
    root = pathlib.Path(path)
    if not root.is_dir():
        return False, "not a directory"
    agents = count_agents(root)
    if agents:
        return True, f"{agents} agent workspace(s)"
    return True, "empty, no agent-* folder yet"


def openbot_dir_candidates(cfg):
    """Folders that could hold openbot.db on this machine, most likely first."""
    seen = []
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        seen.append(str(pathlib.Path(override).expanduser()))
    record = config.record_openbot_config(cfg)
    if record:
        seen.append(record)
    current = str(cfg.get("chat_db_path") or "")
    if current and pathlib.Path(current).name == "openbot.db":
        seen.append(str(pathlib.Path(current).expanduser().parent))
    seen.append(str(config.default_openbot_dir()))
    seen.append(str(pathlib.Path.home() / ".openbot"))
    out = []
    for path in seen:
        if path not in out:
            out.append(path)
    return out


def find_openbot_dir(cfg):
    """The OpenBot data folder that actually holds openbot.db."""
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        return pathlib.Path(override).expanduser()
    for candidate in openbot_dir_candidates(cfg):
        folder = pathlib.Path(candidate)
        if (folder / "openbot.db").is_file():
            return folder
    return None


def discover_host_record(openbot_dir):
    """Unique host record whose openbot_config matches this OpenBot folder."""
    if openbot_dir is None:
        return ""
    try:
        home = config.config_home()
    except config.ConfigMissing:
        return ""
    if home.name == config.CONFIG_HOME_NAME:
        shared = home.parent
    else:
        env_shared = os.environ.get("OPENBOT_SHARED_DIR")
        env_home = os.environ.get("OPENBOT_HOME")
        if env_shared:
            shared = pathlib.Path(env_shared).expanduser()
        elif env_home:
            shared = pathlib.Path(env_home).expanduser() / "Shared"
        else:
            shared = home
    hosts = shared / "openbot-hosts" / "hosts"
    if not hosts.is_dir():
        return ""
    wanted = str(openbot_dir.expanduser().resolve())
    matches = []
    for path in sorted(hosts.glob("*/host.json")):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(document, dict):
            continue
        paths = document.get("paths")
        if not isinstance(paths, dict):
            continue
        value = paths.get("openbot_config")
        if not isinstance(value, str) or not value.strip():
            continue
        if str(pathlib.Path(os.path.expanduser(value.strip())).resolve()) == wanted:
            matches.append(path)
    return str(matches[0]) if len(matches) == 1 else ""


def chat_candidates(cfg=None):
    """Usual local OpenBot chat store locations, most likely first."""
    seen = []
    env = os.environ.get("OPENBOT_DB")
    if env:
        seen.append(os.path.expanduser(env))
    if isinstance(cfg, dict):
        effective = config.openbot_db_path(cfg)
        if effective:
            seen.append(effective)
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        seen.append(str(pathlib.Path(override).expanduser() / "openbot.db"))
    if isinstance(cfg, dict):
        record = config.record_openbot_config(cfg)
        if record:
            seen.append(str(pathlib.Path(record).expanduser() / "openbot.db"))
    home = pathlib.Path.home()
    openbot_home = os.environ.get("OPENBOT_HOME")
    if openbot_home:
        base = pathlib.Path(os.path.expanduser(openbot_home))
        seen.append(str(base / "openbot.db"))
        seen.append(str(base / "openbot.db" / "openbot.db"))
    seen.extend([
        str(config.default_openbot_dir() / "openbot.db"),
        str(home / ".config/OpenBot/openbot.db"),
        str(home / ".openbot/openbot.db"),
        str(home / ".openbot/openbot.db/openbot.db"),
    ])
    for pattern in (".config/*/openbot.db", ".openbot/*/openbot.db"):
        seen.extend(sorted(str(p) for p in home.glob(pattern)))
    out = []
    for path in seen:
        if path not in out:
            out.append(path)
    return out


def inspect_chat(path, cfg):
    """Return (ok, detail) after a read-only open and a table check."""
    target = pathlib.Path(path)
    if not target.is_file():
        return False, "not found"
    try:
        db = sqlite3.connect(f"file:{target}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error as exc:
        return False, f"cannot open read-only: {exc}"
    try:
        names = {row[0] for row in db.execute(
            "select name from sqlite_master where type='table'")}
        needed = [
            cfg["chat_agents_table"], cfg["chat_threads_table"],
            cfg["chat_messages_table"], cfg["chat_routines_table"],
            cfg["chat_routine_triggers_table"],
            cfg["chat_routine_webhooks_table"],
        ]
        missing = [name for name in needed if name not in names]
        if missing:
            return False, "missing table(s): " + ", ".join(missing)
        messages = db.execute(
            f"select count(*) from {cfg['chat_messages_table']}").fetchone()[0]
        return True, f"{messages} messages"
    except sqlite3.Error as exc:
        return False, f"query failed: {exc}"
    finally:
        db.close()


def state_of_install(cfg):
    """What a finished install looks like, read back instead of assumed.

    A setup that prints only "configured" hides a host whose chat store is
    missing or whose routines were never created. These state lines are the
    difference between a config file and a working skill.
    """
    rows = []
    root = pathlib.Path(cfg["agents_root"])
    workspaces = []
    if root.is_dir():
        workspaces = fleet.agent_dirs(root, cfg.get("agent_prefix", "agent-"))
    notes = 0
    roles = 0
    for workspace in workspaces:
        if (workspace / fleet.NOTES_NAME).is_file():
            notes += 1
        head = workspace / fleet.AGENTS_NAME
        if head.is_file():
            text = head.read_text(encoding="utf-8")
            if cfg["role_heading"] in text:
                roles += 1
    rows.append(f"workspaces: {len(workspaces)}, with notes {notes}, "
                f"with a role section {roles}")

    chat_path = cfg.get("chat_db_path") or "not configured"
    rows.append(f"chat store: {chat_path}")

    specs = len([p for p in ROUTINES.glob("*.md")]) if ROUTINES.is_dir() else 0
    rows.append(f"routines: {specs} spec(s) to install from references/routines/")
    return rows


def routine_steps():
    """The commands a fresh host runs after config, in the order that works."""
    return [
        "python3 scripts/routine_spec.py --plan",
        "workspace.py <workspace> <Name> once per agent workspace",
        "install each routine: list_routines, then create or update",
        "save the list_routines answer and run routine_spec.py --check-all <file>",
    ]


def main(argv):
    ap = config.Parser()
    ap.add_argument("--shared-root",
                    help="the host's Shared folder, holding openbot-config")
    ap.add_argument("--agents-root")
    ap.add_argument("--db", help="path to the local OpenBot chat store (openbot.db)")
    ap.add_argument("--host-record", help="path to this host's host.json record")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.shared_root:
        os.environ["OPENBOT_SHARED_DIR"] = os.path.expanduser(args.shared_root)
    try:
        existing = config.config_path()
        directives_default = config.default_directives_path()
    except config.ConfigMissing as exc:
        ask = (f"ASK: where is this host's Shared folder? ({exc}). "
               "Run `python3 scripts/setup.py --shared-root <Shared path>` with the answer.")
        if args.json:
            print(json.dumps({"status": "shared_root_needed", "ask": ask[5:]}))
        else:
            print(ask)
        return 2
    if existing.is_file():
        try:
            cfg = config.load()
        except config.ConfigMissing:
            cfg = dict(config.DEFAULTS)
    else:
        cfg = dict(config.DEFAULTS)
    if not cfg.get("directives_path"):
        cfg["directives_path"] = directives_default

    if args.host_record:
        record_path = pathlib.Path(os.path.expanduser(args.host_record))
        if not record_path.is_file():
            print(f"error: host record not found at {record_path}")
            return 1
        cfg["host_record"] = str(record_path)
    elif not cfg.get("host_record"):
        discovered = discover_host_record(find_openbot_dir(cfg))
        if discovered:
            cfg["host_record"] = discovered
    if cfg.get("host_record"):
        cfg["chat_db_path"] = config.openbot_db_path(cfg)

    pool = [os.path.expanduser(args.agents_root)] if args.agents_root else candidates()
    found = []
    for path in pool:
        ok, detail = inspect(path)
        if ok:
            found.append((path, detail))

    if not found:
        ask = ("ASK: which folder holds the agent workspaces on this machine? "
               "Run `python3 scripts/setup.py --agents-root <path>` with the answer.")
        if args.json:
            print(json.dumps({"status": "missing", "ask": ask[5:]}))
        else:
            print("agents root not found")
            print(ask)
        return 2

    with_agents = [entry for entry in found if "agent workspace" in entry[1]]
    if len(with_agents) == 1:
        chosen, detail = with_agents[0]
    elif len(with_agents) > 1:
        listing = ", ".join(path for path, _ in with_agents)
        ask = (f"ASK: more than one folder holds agent workspaces ({listing}). "
               "Which one is the root? Then run `--agents-root <path>`.")
        if args.json:
            print(json.dumps({"status": "ambiguous", "options": with_agents,
                              "ask": ask[5:]}))
        else:
            print("more than one candidate")
            print(ask)
        return 2
    else:
        chosen, detail = found[0]

    cfg["agents_root"] = chosen

    chat_path, chat_detail = None, ""
    if args.db:
        chat_path = os.path.expanduser(args.db)
        ok, chat_detail = inspect_chat(chat_path, cfg)
        if not ok:
            print(f"error: chat store unusable at {chat_path} ({chat_detail})")
            return 1
    else:
        current = cfg.get("chat_db_path") or ""
        if current:
            ok, chat_detail = inspect_chat(current, cfg)
            if ok:
                chat_path = current
        if not chat_path:
            for candidate in chat_candidates(cfg):
                ok, note = inspect_chat(candidate, cfg)
                if ok:
                    chat_path, chat_detail = candidate, note
                    break
                chat_detail = note
    if chat_path:
        cfg["chat_db_path"] = chat_path

    written = config.save(cfg)
    config.write_manifest(shared_refs=("host/directives.md",))

    if not chat_path:
        ask = ("ASK: where is the local OpenBot chat store (openbot.db) on this "
               "machine? Run `python3 scripts/setup.py --db <path>` with the answer.")
        result = {"status": "chat_missing", "config": str(written),
                  "agents_root": chosen, "detail": detail, "chat_detail": chat_detail,
                  "host_record": cfg.get("host_record") or "",
                  "ask": ask[5:], "state": state_of_install(cfg),
                  "next": routine_steps()}
        if args.json:
            print(json.dumps(result))
        else:
            print(f"agents root: {chosen} ({detail})")
            print(f"config: {written}")
            print(f"chat store not found ({chat_detail})")
            print(ask)
        return 2

    result = {"status": "configured", "config": str(written),
              "agents_root": chosen, "detail": detail,
              "chat_db_path": chat_path, "chat_detail": chat_detail,
              "host_record": cfg.get("host_record") or "",
              "state": state_of_install(cfg), "next": routine_steps()}
    if args.json:
        print(json.dumps(result))
    else:
        print(f"agents root: {chosen} ({detail})")
        print(f"chat store: {chat_path} ({chat_detail})")
        if cfg.get("host_record"):
            print(f"host record: {cfg['host_record']}")
        print(f"config: {written}")
        for line in result["state"]:
            print(f"state: {line}")
        print("next: " + result["next"][0])
        for line in result["next"][1:]:
            print("      " + line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
