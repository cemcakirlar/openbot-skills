#!/usr/bin/env python3
"""Find this host's agent workspaces and write the skill's config.

Probe first, ask second. The only value this script cannot find is the folder
that holds one subfolder per agent, so that one is probed from the operating
system and asked about only when the probe is ambiguous.

    python3 scripts/setup.py                       # probe and write config
    python3 scripts/setup.py --agents-root PATH    # answer the ASK line
    python3 scripts/setup.py --scaffold            # also write an empty directives file
    python3 scripts/setup.py --json                # machine-readable result

Exit 0 configured, 2 one answer needed from the owner, 1 error.
"""

import argparse
import json
import os
import pathlib
import platform
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import fleet  # noqa: E402

SKILL_DIR = pathlib.Path(__file__).resolve().parent.parent
SCHEMA = SKILL_DIR / "references" / "directives-schema.md"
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


def state_of_install(cfg):
    """What a finished install looks like, read back instead of assumed.

    A setup that prints only "configured" hides a host whose directives file was
    never written or whose routines were never created. These three lines are the
    difference between a config file and a working skill.
    """
    rows = []
    root = pathlib.Path(cfg["agents_root"])
    workspaces = []
    if root.is_dir():
        workspaces = fleet.agent_dirs(root, cfg.get("agent_prefix", "agent-"))
    notes = 0
    blocked = 0
    for workspace in workspaces:
        if (workspace / fleet.NOTES_NAME).is_file():
            notes += 1
        head = workspace / fleet.AGENTS_NAME
        if head.is_file():
            text = head.read_text(encoding="utf-8")
            if text.startswith("# Standing Directives") and cfg["role_heading"] in text:
                blocked += 1
    rows.append(f"workspaces: {len(workspaces)}, with notes {notes}, "
                f"with a rule block {blocked}")

    block, path = fleet.block_text(cfg)
    if block is None:
        rows.append(f"directives: not written yet at {path} (one question for the "
                    "owner, then rerun)")
    else:
        headings = sum(1 for line in block.splitlines() if line.startswith("# "))
        rows.append(f"directives: {path.stat().st_size} bytes, "
                    f"{headings} section(s) at {path}")

    specs = len([p for p in ROUTINES.glob("*.md")]) if ROUTINES.is_dir() else 0
    rows.append(f"routines: {specs} spec(s) to install from references/routines/")
    return rows


def routine_steps():
    """The commands a fresh host runs after config, in the order that works."""
    return [
        "python3 scripts/routine_spec.py --plan",
        "apply_directives.py once per workspace, with that agent's name",
        "install each routine: list_routines, then create or update",
        "save the list_routines answer and run routine_spec.py --check-all <file>",
    ]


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
    lines = ["<!-- One line per rule, in the owner's words. Nothing is prefilled. -->", ""]
    for name, purpose, budget in sections():
        lines += [f"# {name}", "",
                  f"<!-- {purpose} ({budget} bullets) -->", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")
    return path, True


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--agents-root")
    ap.add_argument("--directives", help="override the directives file path")
    ap.add_argument("--scaffold", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    existing = config.config_path()
    if existing.is_file() and not args.force:
        try:
            cfg = config.load()
        except config.ConfigMissing:
            cfg = dict(config.DEFAULTS)
    else:
        cfg = dict(config.DEFAULTS)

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
    if args.directives:
        cfg["directives_path"] = os.path.expanduser(args.directives)
    written = config.save(cfg)

    directives_note = None
    if args.scaffold:
        path, created = scaffold(cfg["directives_path"], force=args.force)
        directives_note = f"{'created' if created else 'kept'} {path}"

    result = {"status": "configured", "config": str(written),
              "agents_root": chosen, "detail": detail,
              "state": state_of_install(cfg), "next": routine_steps()}
    if directives_note:
        result["directives"] = directives_note
    if args.json:
        print(json.dumps(result))
    else:
        print(f"agents root: {chosen} ({detail})")
        print(f"config: {written}")
        block, block_path = fleet.block_text(cfg)
        if directives_note:
            print(f"directives: {directives_note}")
        elif block is None:
            print(f"ASK: write the directives file at {block_path} with the owner, "
                  "or rerun with --scaffold for an empty skeleton.")
        for line in result["state"]:
            print(f"state: {line}")
        print("next: " + result["next"][0])
        for line in result["next"][1:]:
            print("      " + line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
