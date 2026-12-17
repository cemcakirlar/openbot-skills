#!/usr/bin/env python3
"""Write this host's config for host-manager.

The probe looks for the two folders a host is expected to carry, and for the
local OpenBot chat store. It asks only when it finds more than one candidate,
and writes nothing inside the skill folder: the config belongs at
<Shared>/openbot-config/skills/host-manager/config.json. State, scratch work
and the ownership manifest sit beside it in that same skill folder; host-wide
files such as the standing directives stay under <Shared>/openbot-config/host/.

    python3 scripts/setup.py
    python3 scripts/setup.py --shared-root PATH
    python3 scripts/setup.py --set shared_root=~/OpenBot/Shared
    python3 scripts/setup.py --set chat_db_path=~/OpenBot/openbot.db
    python3 scripts/setup.py --set dashboard_timezone=Europe/Warsaw
    python3 scripts/setup.py --set dashboard_runs=12
    python3 scripts/setup.py --set runtime=docker
    python3 scripts/setup.py --set agent_email_pattern='{agent}@{host}.example.com'
    python3 scripts/setup.py --list-samples
    python3 scripts/setup.py --directives empty
    python3 scripts/setup.py --directives sample:<name>
    python3 scripts/setup.py --json

When the standing-directives file is missing, setup prints an `ASK:` line and
exits 2 so the owner can choose an empty scaffold or one of the samples under
`samples/directives/`. Answer with `--directives empty` or
`--directives sample:<name>`; `--scaffold` is kept as an alias for
`--directives empty`. It refuses to overwrite an existing directives file
unless `--force` is passed. When `agent_email_pattern` is missing or invalid,
setup also prints an `ASK:` line and exits 2; answer with `--set
agent_email_pattern=...`.

Exit 0 configured, exit 2 one or more answers needed, exit 1 error or bad usage.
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
SAMPLES = SKILL_DIR / "samples" / "directives"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import config  # noqa: E402
import identity  # noqa: E402

FOLDERS = {"agents_root": "Agents", "shared_root": "Shared"}
SETTABLE = ("chat_db_path", "directives_path", "dashboard_timezone", "dashboard_runs",
            "runtime", "agent_email_pattern")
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
    return config.default_openbot_dir()


def openbot_candidates(data):
    """Folders that could be this machine's OpenBot data folder, in order."""
    seen = []
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        return [str(pathlib.Path(override).expanduser())]
    recorded = config.record_openbot_config(data)
    if recorded:
        seen.append(recorded)
    own = data.get("paths") if isinstance(data.get("paths"), dict) else {}
    value = own.get("openbot_config")
    if isinstance(value, str) and value.strip():
        seen.append(config.expand(value.strip()))
    seen.append(str(config.default_openbot_dir()))
    chat = str(data.get("chat_db_path") or "").strip()
    if chat:
        chat_path = pathlib.Path(config.expand(chat))
        if chat_path.name == "openbot.db":
            seen.append(str(chat_path.parent))
    seen.append(str(pathlib.Path.home() / ".openbot"))
    out = []
    for path in seen:
        if path not in out:
            out.append(path)
    return out


def detect_openbot_dir(data):
    """The OpenBot data folder that actually holds openbot.db."""
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        return pathlib.Path(override).expanduser()
    for candidate in openbot_candidates(data):
        folder = pathlib.Path(candidate)
        if (folder / "openbot.db").is_file():
            return folder
    return None


def chat_candidates(data=None):
    seen = []
    env = os.environ.get("OPENBOT_DB")
    if env:
        seen.append(str(pathlib.Path(env).expanduser()))
    if isinstance(data, dict):
        own = data.get("paths") if isinstance(data.get("paths"), dict) else {}
        value = own.get("openbot_config")
        if isinstance(value, str) and value.strip():
            seen.append(str(pathlib.Path(config.expand(value.strip())).expanduser() / "openbot.db"))
        recorded = config.record_openbot_config(data)
        if recorded:
            seen.append(str(pathlib.Path(recorded).expanduser() / "openbot.db"))
        if data.get("chat_db_path"):
            seen.append(str(pathlib.Path(config.expand(data["chat_db_path"]))))
    seen.append(str(openbot_dir() / "openbot.db"))
    seen.append(str(pathlib.Path.home() / ".openbot" / "openbot.db"))
    seen.append(str(pathlib.Path.home() / ".openbot" / "openbot.db" / "openbot.db"))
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


def samples():
    """Names of the standing-directives samples shipped with this skill."""
    if not SAMPLES.is_dir():
        return []
    return sorted(path.stem for path in SAMPLES.glob("*.md") if path.is_file())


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


def copy_sample(directives_path, name, force=False):
    """Copy one shipped sample to the host's directives path."""
    source = SAMPLES / f"{name}.md"
    if not source.is_file():
        raise ValueError(f"unknown directives sample {name!r}; choose one of {samples()}")
    text = source.read_text(encoding="utf-8").strip("\n")
    if not text.startswith("# ") or not any(line.lstrip().startswith("- ")
                                              for line in text.splitlines()):
        raise ValueError(f"sample {name!r} is not a usable directives block")
    path = pathlib.Path(os.path.expanduser(directives_path))
    if path.exists() and not force:
        return path, False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8")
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
    parser.add_argument("--directives", metavar="CHOICE",
                        help="empty, or sample:<name> from samples/directives/")
    parser.add_argument("--scaffold", action="store_true",
                        help="alias for --directives empty")
    parser.add_argument("--list-samples", action="store_true",
                        help="list the shipped standing-directives samples and exit")
    parser.add_argument("--force", action="store_true",
                        help="with --directives, overwrite an existing directives file")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.list_samples:
        names = samples()
        if args.json:
            print(json.dumps({"samples": names}, indent=2))
        elif names:
            for name in names:
                print(name)
        else:
            print("no directives samples shipped")
        return 0

    if args.scaffold and args.directives:
        print("error: use either --scaffold or --directives, not both")
        return 1
    directive_choice = "empty" if args.scaffold else args.directives
    if directive_choice:
        if directive_choice != "empty":
            if not directive_choice.startswith("sample:"):
                print(f"error: --directives expects 'empty' or 'sample:<name>', "
                      f"got {directive_choice!r}; samples: {', '.join(samples()) or 'none'}")
                return 1
            sample_name = directive_choice.split(":", 1)[1]
            if sample_name not in samples():
                print(f"error: unknown directives sample {sample_name!r}; "
                      f"choose one of: {', '.join(samples()) or 'none'}")
                return 1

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
            elif key == "runtime":
                if value not in config.RUNTIMES:
                    print("error: runtime must be docker or native")
                    return 1
                explicit[key] = value
            elif key == "dashboard_runs":
                try:
                    runs = int(value)
                except ValueError:
                    runs = 0
                if runs < 1 or runs > 60:
                    print("error: dashboard_runs must be a number from 1 to 60")
                    return 1
                explicit[key] = runs
            elif key == "agent_email_pattern":
                problem = identity.pattern_problem(value)
                if problem:
                    print(f"error: {problem}")
                    return 1
                explicit[key] = value.strip()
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

    previous_paths = data.get("paths") if isinstance(data.get("paths"), dict) else {}
    data["paths"] = {
        "agents_root": found["agents_root"],
        "shared_root": found["shared_root"],
        "openbot_config": str(previous_paths.get("openbot_config") or ""),
    }
    for key, value in explicit.items():
        data[key] = value
    if not data.get("runtime"):
        data["runtime"] = config.default_runtime(config.machine_os())
    if data["runtime"] not in config.RUNTIMES:
        print(f"error: runtime must be one of {list(config.RUNTIMES)}, got {data['runtime']!r}")
        return 1

    detected = detect_openbot_dir(data)
    if detected is not None:
        data["paths"]["openbot_config"] = str(detected)

    chat_path = data.get("chat_db_path") or ""
    chat_detail = ""
    if "chat_db_path" in explicit:
        ok, chat_detail = inspect_chat(chat_path)
        if not ok:
            print(f"error: chat store unusable at {chat_path} ({chat_detail})")
            return 1
    else:
        chat_path = ""
        for candidate in chat_candidates(data):
            ok, detail = inspect_chat(candidate)
            if ok:
                chat_path, chat_detail = candidate, detail
                data["chat_db_path"] = candidate
                break
        if not chat_path:
            old = data.get("chat_db_path") or ""
            ok, detail = inspect_chat(old) if old else (False, "not found")
            chat_path, chat_detail = old, detail
    path = config.save(data)
    config.write_manifest(shared_refs=("host/directives.md",))

    directive_file = pathlib.Path(data["directives_path"])
    directives_note = None
    directives_needed = False
    if directive_choice:
        if directive_choice == "empty":
            target, created = scaffold(data["directives_path"], force=args.force)
            directives_note = f"{'created' if created else 'kept'} {target} (empty scaffold)"
        else:
            sample_name = directive_choice.split(":", 1)[1]
            target, created = copy_sample(data["directives_path"], sample_name,
                                          force=args.force)
            directives_note = (f"{'copied' if created else 'kept'} {target} "
                               f"(sample: {sample_name})")
    elif not directive_file.is_file():
        directives_needed = True

    sample_names = samples()
    ask_lines = []
    if directives_needed:
        options = ", ".join(sample_names) or "none shipped"
        ask_lines.append(
            "ASK: standing directives are not written. Start with an empty scaffold "
            f"or copy a sample ({options})? Run `python3 scripts/setup.py "
            "--directives empty` or `python3 scripts/setup.py "
            "--directives sample:<name>`."
        )
    pattern_problem = identity.pattern_problem(data.get("agent_email_pattern") or "")
    if pattern_problem:
        ask_lines.append(
            f"ASK: {pattern_problem}. Run `python3 scripts/setup.py --set "
            "agent_email_pattern='{agent}@{host}.example.com'` with this host's "
            "email form."
        )

    store_ok, store_detail = inspect_chat(data.get("chat_db_path") or "") \
        if data.get("chat_db_path") else (False, "not found")
    if args.json:
        payload = {
            "config": str(path), "paths": data["paths"],
            "openbot_config": data["paths"].get("openbot_config") or "",
            "chat_db_path": data.get("chat_db_path") or "",
            "chat_store": store_detail if store_ok else "not found",
            "runtime": data.get("runtime") or "",
            "agent_email_pattern": data.get("agent_email_pattern") or "",
            "directives_path": data["directives_path"],
            "directives": directives_note,
            "samples": sample_names,
        }
        if ask_lines:
            status = "directives_needed" if directives_needed else "agent_email_pattern_needed"
            payload.update(status=status, ask=" ".join(line[5:] for line in ask_lines))
        print(json.dumps(payload, indent=2))
    else:
        print(f"configured {path}")
        print(f"  agents root   {data['paths']['agents_root']}")
        print(f"  shared root   {data['paths']['shared_root']}")
        if data["paths"].get("openbot_config"):
            print(f"  openbot       {data['paths']['openbot_config']}")
        else:
            print("  openbot       not found (no openbot.db in the probed folder)")
        if data.get("chat_db_path"):
            print(f"  chat store    {data['chat_db_path']} ({store_detail})")
        else:
            print("  chat store    not found; hm verify names the missing store")
        if data.get("runtime"):
            print(f"  runtime       {data['runtime']}")
        if data.get("agent_email_pattern"):
            print(f"  agent email   {data['agent_email_pattern']}")
        if directives_note:
            print(f"  directives    {directives_note}")
        elif directive_file.is_file() and directive_file.read_text(
                encoding="utf-8").lstrip().startswith("# "):
            print(f"  directives    {directive_file} ({directive_file.stat().st_size} bytes)")
        else:
            print(f"  directives    not written yet at {directive_file}")
        for line in ask_lines:
            print(line)
        if not ask_lines:
            print("next: bin/hm apply")
    return 2 if ask_lines else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
