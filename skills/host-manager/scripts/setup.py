#!/usr/bin/env python3
"""Write this host's config for host-manager.

The probe looks for the two folders a host is expected to carry, and for the
local OpenBot chat store. It asks only when it finds more than one candidate,
and writes nothing inside the skill folder: the config belongs at
<Shared>/openbot-config/config/host-manager.json. State goes to
<Shared>/openbot-config/state/host-manager and scratch work to
<Shared>/openbot-config/temp/host-manager.

    python3 scripts/setup.py
    python3 scripts/setup.py --shared-root PATH
    python3 scripts/setup.py --set shared_root=~/OpenBot/Shared
    python3 scripts/setup.py --set chat_db_path=~/OpenBot/openbot.db
    python3 scripts/setup.py --set dashboard_timezone=Europe/Warsaw
    python3 scripts/setup.py --set dashboard_runs=12
    python3 scripts/setup.py --scaffold
    python3 scripts/setup.py --json

`--scaffold` writes an empty standing-directives file: the section headings and
one comment each, no rules. It refuses to overwrite an existing file unless
`--force` is passed.

Exit 0 configured, exit 2 one answer needed, exit 1 error or bad usage.
"""

import argparse
import json
import os
import pathlib
import sqlite3
import sys
from zoneinfo import ZoneInfo

HERE = pathlib.Path(__file__).resolve().parent
SKILL_DIR = HERE.parent
SCHEMA = SKILL_DIR / "references" / "directives-schema.md"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import config  # noqa: E402

FOLDERS = {"agents_root": "Agents", "shared_root": "Shared"}
SETTABLE = ("chat_db_path", "directives_path", "dashboard_timezone", "dashboard_runs")
CHAT_TABLES = ("projection_agents", "projection_threads", "projection_thread_messages")


def candidates(name):
    """Folders that could hold this name, most likely first. Never a guess."""
    home = pathlib.Path.home()
    out = []
    openbot_home = os.environ.get("OPENBOT_HOME")
    if openbot_home:
        out.append(pathlib.Path(os.path.expanduser(openbot_home)) / name)
    out.append(home / "OpenBot" / name)
    out.append(home / name)
    seen = []
    for path in out:
        if path not in seen:
            seen.append(path)
    return seen


def probe():
    found, ambiguous = {}, {}
    for key, name in FOLDERS.items():
        existing = [path for path in candidates(name) if path.is_dir()]
        if len(existing) == 1:
            found[key] = str(existing[0])
        elif len(existing) > 1:
            ambiguous[key] = [str(path) for path in existing]
        else:
            found[key] = str(candidates(name)[0])
    return found, ambiguous


def openbot_dir():
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        return pathlib.Path(override).expanduser()
    return pathlib.Path("~/.config/OpenBot").expanduser()


def chat_candidates():
    seen = []
    env = os.environ.get("OPENBOT_DB")
    if env:
        seen.append(str(pathlib.Path(env).expanduser()))
    seen.append(str(openbot_dir() / "openbot.db"))
    seen.append(str(pathlib.Path("~/.openbot/openbot.db").expanduser()))
    seen.append(str(pathlib.Path("~/.openbot/openbot.db/openbot.db").expanduser()))
    out = []
    for path in seen:
        if path not in out:
            out.append(path)
    return out


def inspect_chat(path):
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
        missing = [name for name in CHAT_TABLES if name not in names]
        if missing:
            return False, "missing table(s): " + ", ".join(missing)
        count = db.execute(f"select count(*) from {CHAT_TABLES[-1]}").fetchone()[0]
        return True, f"{count} messages"
    except sqlite3.Error as exc:
        return False, f"query failed: {exc}"
    finally:
        db.close()


def sections():
    """Read the section headings from the schema table, in order."""
    names = []
    in_table = False
    for line in SCHEMA.read_text(encoding="utf-8").splitlines():
        if line.startswith("| # | Section |"):
            in_table = True
            continue
        if in_table:
            if not line.startswith("|"):
                break
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if len(cells) > 1 and cells[0].isdigit():
                names.append((cells[1], cells[2], cells[3]))
    return names


def scaffold(directives_path, force=False):
    path = pathlib.Path(os.path.expanduser(directives_path))
    if path.exists() and not force:
        return path, False
    lines = []
    for name, purpose, budget in sections():
        lines += [f"# {name}", "",
                  f"<!-- One line per rule, in the owner's words: {purpose} "
                  f"({budget} bullets) -->", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")
    return path, True


class Parser(argparse.ArgumentParser):
    """Bad usage is a general error (exit 1); exit 2 means an answer is needed."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def main(argv):
    parser = Parser()
    parser.add_argument("--shared-root",
                        help="the host's Shared folder, holding openbot-config")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    parser.add_argument("--scaffold", action="store_true",
                        help="write an empty standing-directives file")
    parser.add_argument("--force", action="store_true",
                        help="with --scaffold, overwrite an existing directives file")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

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

    data = json.loads(json.dumps(config.DEFAULTS))
    if existing.is_file():
        try:
            data = config.load()
        except config.ConfigMissing:
            pass
    if not data.get("directives_path"):
        data["directives_path"] = directives_default
    for key in config.PATH_KEYS:
        if data.get(key):
            data[key] = os.path.expanduser(str(data[key]))

    found, ambiguous = probe()
    explicit = {}
    for pair in args.set:
        key, sep, value = pair.partition("=")
        if not sep:
            print(f"error: --set expects KEY=VALUE, got {pair!r}")
            return 1
        if key in FOLDERS:
            found[key] = os.path.expanduser(value)
            ambiguous.pop(key, None)
        elif key in SETTABLE:
            if key == "dashboard_timezone":
                explicit[key] = value.strip()
            elif key == "dashboard_runs":
                try:
                    runs = int(value)
                except ValueError:
                    runs = 0
                if runs < 1 or runs > 60:
                    print("error: dashboard_runs must be a number from 1 to 60")
                    return 1
                explicit[key] = runs
            else:
                explicit[key] = os.path.expanduser(value)
        else:
            print(f"error: --set expects one of {sorted(list(FOLDERS) + list(SETTABLE))}, "
                  f"got {key!r}")
            return 1

    if "dashboard_timezone" in explicit:
        try:
            ZoneInfo(explicit["dashboard_timezone"])
        except Exception as exc:
            print(f"error: unknown dashboard_timezone "
                  f"{explicit['dashboard_timezone']!r}: {exc}")
            return 1

    if ambiguous:
        key = sorted(ambiguous)[0]
        options = " or ".join(ambiguous[key])
        print(f"ASK: which folder is `{key}` on this machine, {options}? "
              f"Run: python3 scripts/setup.py --set {key}=<path>")
        return 2

    data["paths"] = {"agents_root": found["agents_root"], "shared_root": found["shared_root"]}
    for key, value in explicit.items():
        data[key] = value

    chat_path = data.get("chat_db_path") or ""
    chat_detail = ""
    if chat_path:
        ok, chat_detail = inspect_chat(chat_path)
        if not ok and "chat_db_path" in explicit:
            print(f"error: chat store unusable at {chat_path} ({chat_detail})")
            return 1
    if not chat_path or not inspect_chat(chat_path)[0]:
        for candidate in chat_candidates():
            ok, detail = inspect_chat(candidate)
            if ok:
                chat_path, chat_detail = candidate, detail
                data["chat_db_path"] = candidate
                break
    path = config.save(data)

    directives_note = None
    if args.scaffold:
        target, created = scaffold(data["directives_path"], force=args.force)
        directives_note = f"{'created' if created else 'kept'} {target}"

    store_ok, store_detail = inspect_chat(data.get("chat_db_path") or "") \
        if data.get("chat_db_path") else (False, "not found")
    if args.json:
        print(json.dumps({
            "config": str(path), "paths": data["paths"],
            "chat_db_path": data.get("chat_db_path") or "",
            "chat_store": store_detail if store_ok else "not found",
            "directives_path": data["directives_path"],
            "directives": directives_note,
        }, indent=2))
    else:
        print(f"configured {path}")
        print(f"  agents root   {data['paths']['agents_root']}")
        print(f"  shared root   {data['paths']['shared_root']}")
        if data.get("chat_db_path"):
            print(f"  chat store    {data['chat_db_path']} ({store_detail})")
        else:
            print("  chat store    not found; hm verify names the missing store")
        block = ""
        directive_file = pathlib.Path(data["directives_path"])
        if directives_note:
            print(f"  directives    {directives_note}")
        elif directive_file.is_file() and directive_file.read_text(
                encoding="utf-8").lstrip().startswith("# "):
            print(f"  directives    {directive_file} ({directive_file.stat().st_size} bytes)")
        else:
            print(f"  directives    not written yet at {directive_file} "
                  "(--scaffold writes an empty skeleton)")
        print("next: bin/hm apply")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
