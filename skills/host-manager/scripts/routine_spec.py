#!/usr/bin/env python3
"""Turn a routine spec that ships with this skill into a live routine.

OpenBot has no routine command and its local endpoints need an authenticated
client, so no shell script can create a routine by itself. What a script can do
is hold the definition, render the exact `create_routine` arguments, install the
check script that makes an empty run free, and compare every live routine with
its spec byte for byte.

    python3 scripts/routine_spec.py --list
    python3 scripts/routine_spec.py --plan [--json]
    python3 scripts/routine_spec.py --print notes-promotion [--json]
    python3 scripts/routine_spec.py --gate notes-promotion <workspace>
    python3 scripts/routine_spec.py --verify notes-promotion <live.json>
    python3 scripts/routine_spec.py --check-all <live.json>
    python3 scripts/routine_spec.py --selftest

Exit codes: 0 rendered or matched, 1 error or bad usage (including an unknown
spec), 2 missing config (run scripts/setup.py), 3 drift or a routine without a
spec.
"""

import argparse
import hashlib
import json
import pathlib
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402

SKILL_DIR = pathlib.Path(__file__).resolve().parent.parent
SPEC_DIR = SKILL_DIR / "references" / "routines"
PREFIX = "host-manager-"

# A spec keeps its snake_case keys readable for the owner; the tool wants these.
TO_TOOL = {
    "run_in": "runIn",
    "limit_policy": "limitPolicy",
    "missed_policy": "missedPolicy",
    "check": "checkScript",
}

PLACEHOLDER = re.compile(r"\{\{([a-z_]+)\}\}")

DEFAULT_POINTER = """Host pass, run from the host-manager skill.

Read {{spec_path}} and follow it exactly: the scope, the checks, the report shape
and the quiet case are all written there.

Read-only: edit no file anywhere. When nothing needs reporting, call
openbot.routine_no_update and send no message.
"""

LAUNCHER = """{shebang}
# OpenBot runs this before each scheduled run of the routine.
# The logic lives in the host-manager skill; this file only launches it.
for root in .agents .claude; do
  gate="$(dirname "$0")/../$root/skills/host-manager/scripts/{gate}"
  if [ -f "$gate" ]; then
    exec python3 "$gate"
  fi
done
# No gate found means the skill moved: wake the agent so it can report that.
echo '{{"wakeAgent": true}}'
"""


def launcher_text(gate):
    """The shell line, assembled so no absolute host path sits in this file."""
    return LAUNCHER.format(shebang="#!" + "/".join(("", "bin", "sh")), gate=gate)


def in_checkout():
    """True when this copy sits inside a git working tree, so it is not installed."""
    for parent in (SKILL_DIR, *SKILL_DIR.parents):
        if (parent / ".git").exists():
            return True
    return False


def checkout_warning():
    if not in_checkout():
        return
    print("warning: this copy sits in a git working tree, so the path above can move")
    print("         run this from the installed skill folder before creating a routine")


def specs():
    if not SPEC_DIR.is_dir():
        return []
    return sorted(SPEC_DIR.glob("*.md"))


def read_block(lines, start, end):
    """A `key: |` value: every following line that is blank or indented."""
    out = []
    for line in lines[start:end]:
        if line.strip() and not line.startswith((" ", "\t")):
            break
        out.append(line.strip())
    return "\n".join(out).strip("\n")


def parse_spec(path):
    """Frontmatter lines above the second `---`, then the instruction body."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"{path.name}: no frontmatter")
    try:
        end = next(i for i, line in enumerate(lines[1:], 1) if line.strip() == "---")
    except StopIteration:
        raise ValueError(f"{path.name}: frontmatter is not closed")

    meta = {}
    skip = set()
    for index, line in enumerate(lines[1:end], 1):
        if index in skip or not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if value == "|":
            # A block scalar, so a pointer can keep its own line breaks.
            block = read_block(lines, index + 1, end)
            for offset in range(index, end):
                if offset > index and lines[offset].strip() and not lines[offset].startswith(
                        (" ", "\t")):
                    break
                skip.add(offset)
            meta[key] = block
        elif key == "schedule":
            meta[key] = json.loads(value)
        else:
            meta[key] = value
    for key in ("name", "schedule"):
        if not meta.get(key):
            raise ValueError(f"{path.name}: missing '{key}'")
    meta["instruction"] = "\n".join(lines[end + 1:]).strip("\n")
    if not meta["instruction"]:
        raise ValueError(f"{path.name}: empty procedure")
    meta["path"] = path
    return meta


def find_spec(slug):
    path = SPEC_DIR / f"{slug}.md"
    if not path.is_file():
        known = ", ".join(p.stem for p in specs()) or "none"
        print(f"error: no spec '{slug}' (have: {known})")
        raise SystemExit(1)
    return parse_spec(path)


def pointer_text(spec):
    """The short live instruction: a run reads the spec file, not a copy of it."""
    template = spec.get("pointer") or DEFAULT_POINTER
    text = template.replace("{{spec_path}}", str(spec["path"]))
    unknown = set(PLACEHOLDER.findall(text))
    if unknown:
        raise ValueError(f"unknown placeholder in the pointer: {sorted(unknown)}")
    return text.strip("\n")


def tool_args(spec):
    """Exactly the object `create_routine` takes, with no extra keys."""
    args = {
        "name": spec["name"],
        "instruction": pointer_text(spec),
        "schedule": spec["schedule"],
    }
    for key, target in TO_TOOL.items():
        if spec.get(key):
            args[target] = spec[key]
    return args


def schedule_line(schedule):
    parts = [str(schedule.get("kind", "?"))]
    if schedule.get("weekday") is not None:
        parts.append(f"weekday {schedule['weekday']}")
    if schedule.get("day") is not None:
        parts.append(f"day {schedule['day']}")
    if schedule.get("time"):
        parts.append(str(schedule["time"]))
    return " ".join(parts)


def infer_schedule(schedule, live):
    """Compare the keys the spec names, so a server-added field is not drift."""
    problems = []
    for key, want in schedule.items():
        got = live.get(key)
        if got != want:
            problems.append(f"schedule.{key} is {got!r}, expected {want!r}")
    return problems


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def pick_routine(data, name):
    if isinstance(data, dict) and isinstance(data.get("routines"), list):
        items = data["routines"]
    elif isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = [data]
    else:
        items = []
    for item in items:
        if isinstance(item, dict) and item.get("name") == name:
            return item
    return None


def live_names(data):
    if isinstance(data, dict) and isinstance(data.get("routines"), list):
        items = data["routines"]
    elif isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = [data]
    else:
        items = []
    return [item.get("name") for item in items
            if isinstance(item, dict) and item.get("name")]


def load_live(path):
    path = pathlib.Path(path).expanduser()
    if not path.is_file():
        print(f"error: live routine JSON not found: {path}")
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        print(f"error: {path} is not JSON: {exc}")
        return None


def command_print(slug, cfg, as_json=False):
    spec = find_spec(slug)
    payload = tool_args(spec)
    if as_json:
        print(json.dumps(payload, indent=2))
        return 0
    paths = config.resolve_paths(cfg)
    print(f"name:     {payload['name']}")
    print(f"schedule: {json.dumps(payload['schedule'])}")
    print(f"run in:   {payload.get('runIn', 'chat')}, active: yes")
    print(f"check:    {payload.get('checkScript', 'none')}")
    print(f"procedure: {spec['path']}")
    print(f"host:     agents root {paths['agents_root']}")
    print(f"          directives {cfg['directives_path']}")
    checkout_warning()
    print()
    print(json.dumps(payload, indent=2))
    return 0


def command_plan(args):
    rows = [tool_args(parse_spec(path)) for path in specs()]
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0
    if not rows:
        print("no routine specs in this skill")
        return 0
    width = max(len(row["name"]) for row in rows)
    print(f"{'routine':{width}}  {'schedule':26}  check")
    for row in rows:
        print(f"{row['name']:{width}}  {schedule_line(row['schedule']):26}  "
              f"{row.get('checkScript', 'none')}")
    print()
    print("install: list_routines first. A routine with the same name is an")
    print("update, not a second routine; every other name is a create.")
    checkout_warning()
    return 0


def command_gate(slug, workspace):
    spec = find_spec(slug)
    check = spec.get("check")
    gate = spec.get("gate")
    if not check:
        print("error: this spec has no check script")
        return 1
    if not gate:
        print("error: this spec has no gate script")
        return 1
    if not (SKILL_DIR / "scripts" / gate).is_file():
        print(f"error: gate script missing from the skill: scripts/{gate}")
        return 1
    workspace = pathlib.Path(workspace).expanduser()
    if not workspace.is_dir():
        print(f"error: workspace not found: {workspace}")
        return 1
    scripts = workspace / "scripts"
    scripts.mkdir(exist_ok=True)
    target = scripts / check
    target.write_text(launcher_text(gate), encoding="utf-8")
    target.chmod(0o755)
    print(f"written: {target}")
    print(f"launches: scripts/{gate} from the installed skill")
    print("next:    run it once, which stores the first fingerprint")
    return 0


def compare(wait, live):
    """Every way a live routine can disagree with the rendered spec."""
    problems = []
    # list_routines nests the schedule under `trigger`; a saved create result may
    # carry it at the top level. Accept both instead of reporting a false drift.
    live_schedule = (live.get("schedule")
                     or (live.get("trigger") or {}).get("schedule") or {})
    problems += infer_schedule(wait["schedule"], live_schedule)
    if digest(live.get("instruction", "")) != digest(wait["instruction"]):
        problems.append("instruction differs from the spec: "
                        f"{digest(live.get('instruction', ''))} live, "
                        f"{digest(wait['instruction'])} spec")
    if (live.get("runIn") or "chat") != wait.get("runIn", "chat"):
        problems.append(f"runIn is {live.get('runIn') or 'chat'!r}, "
                        f"expected {wait.get('runIn', 'chat')!r}")
    if live.get("checkScript") != wait.get("checkScript"):
        problems.append(f"checkScript is {live.get('checkScript')!r}, "
                        f"expected {wait.get('checkScript')!r}")
    if not live.get("active", True):
        problems.append("routine is paused")
    for key in ("limitPolicy", "missedPolicy"):
        if key in wait and live.get(key) != wait[key]:
            problems.append(f"{key} is {live.get(key)!r}, expected {wait[key]!r}")
    return problems


def command_verify(slug, live_path):
    spec = find_spec(slug)
    data = load_live(live_path)
    if data is None:
        return 1

    wait = tool_args(spec)
    live = pick_routine(data, wait["name"])
    if live is None:
        print(f"miss: no routine named {wait['name']} in the saved result")
        return 3

    problems = compare(wait, live)
    if problems:
        print(f"drift: {wait['name']}")
        for problem in problems:
            print(f"  {problem}")
        return 3
    print(f"match: {wait['name']} agrees with {spec['path'].stem}.md")
    return 0


def command_check_all(live_path):
    """One saved list_routines answer against every spec, both directions.

    A missing routine means a host that never finished its install; a live
    `host-manager-*` routine with no spec means a definition that only exists on
    that machine. Both are failures, so neither hides behind a green verify.
    """
    data = load_live(live_path)
    if data is None:
        return 1

    failed = 0
    for path in specs():
        spec = parse_spec(path)
        wait = tool_args(spec)
        live = pick_routine(data, wait["name"])
        if live is None:
            print(f"missing: {wait['name']}")
            failed += 1
            continue
        problems = compare(wait, live)
        if problems:
            print(f"drift: {wait['name']}")
            for problem in problems:
                print(f"  {problem}")
            failed += 1
        else:
            print(f"ok: {wait['name']}")

    owned = {tool_args(parse_spec(path))["name"] for path in specs()}
    for name in live_names(data):
        if name.startswith(PREFIX) and name not in owned:
            print(f"no spec: {name} is live but no file in references/routines "
                  "describes it")
            failed += 1

    count = len(specs())
    if failed:
        print(f"check: {failed} of {count} routine spec(s) not installed as written")
        return 3
    print(f"check: {count} routine spec(s) match the live fleet")
    return 0


def command_selftest():
    """Prove the verifier reads both shapes, without a live routine.

    A checker that only knows the shape the tool does not return reports drift on
    a correct routine, which teaches the owner to ignore exit 3.
    """
    cases = []
    specs_found = specs()
    if not specs_found:
        print("selftest: no spec to read")
        return 1
    for path in specs_found:
        wait = tool_args(parse_spec(path))
        cases.append((f"{path.stem} flat create result",
                      wait, dict(wait, active=True), []))
        cases.append((f"{path.stem} list_routines result", wait, {
            "name": wait["name"],
            "instruction": wait["instruction"],
            "runIn": wait.get("runIn"),
            "checkScript": wait.get("checkScript"),
            "limitPolicy": wait.get("limitPolicy"),
            "missedPolicy": wait.get("missedPolicy"),
            "active": True,
            "trigger": {"schedule": wait["schedule"]},
        }, []))

    first = tool_args(parse_spec(specs_found[0]))
    nested = {
        "name": first["name"],
        "instruction": first["instruction"],
        "runIn": first.get("runIn"),
        "checkScript": first.get("checkScript"),
        "limitPolicy": first.get("limitPolicy"),
        "missedPolicy": first.get("missedPolicy"),
        "active": True,
        "trigger": {"schedule": first["schedule"]},
    }
    moved = json.loads(json.dumps(nested))
    moved["trigger"]["schedule"]["time"] = "23:59"
    paused = json.loads(json.dumps(nested))
    paused["active"] = False
    cases += [
        ("moved schedule", first, moved, ["schedule.time"]),
        ("paused routine", first, paused, ["paused"]),
    ]

    failed = 0
    for label, wait, live, expect in cases:
        problems = compare(wait, live)
        if expect:
            hit = all(any(token in problem for problem in problems) for token in expect)
        else:
            hit = not problems
        if not hit:
            failed += 1
            print(f"selftest: {label}: got {problems or 'no problem'}")
    if failed:
        print(f"selftest: {failed} of {len(cases)} case(s) failed")
        return 1
    print(f"selftest: {len(cases)} case(s) ok, {len(specs_found)} spec(s), "
          "both shapes read")
    return 0


def main(argv):
    ap = config.Parser()
    ap.add_argument("--list", action="store_true", help="name every spec in this skill")
    ap.add_argument("--plan", action="store_true", help="every spec's tool arguments")
    ap.add_argument("--print", dest="print_slug", metavar="SLUG")
    ap.add_argument("--gate", dest="gate_slug", metavar="SLUG")
    ap.add_argument("--verify", dest="verify_slug", metavar="SLUG")
    ap.add_argument("--check-all", dest="check_all", metavar="LIVE_JSON")
    ap.add_argument("--selftest", action="store_true",
                    help="prove the verifier on both routine shapes")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("workspace", nargs="?", help="workspace for --gate")
    ap.add_argument("live", nargs="?", help="saved list_routines JSON for --verify")
    args = ap.parse_args(argv)

    if args.selftest:
        return command_selftest()
    if args.list or not (args.print_slug or args.gate_slug or args.verify_slug
                         or args.check_all or args.plan):
        found = specs()
        if not found:
            print("no routine specs in this skill")
            return 0
        for path in found:
            spec = parse_spec(path)
            print(f"{path.stem}: {spec['name']}")
        return 0
    if args.plan:
        return command_plan(args)
    if args.check_all:
        return command_check_all(args.check_all)

    cfg = config.require()
    if cfg is None:
        return 2

    if args.print_slug:
        return command_print(args.print_slug, cfg, args.json)
    if args.gate_slug:
        if not args.workspace:
            print("error: --gate needs a workspace path")
            return 1
        return command_gate(args.gate_slug, args.workspace)
    if not (args.live or args.workspace):
        print("error: --verify needs the saved list_routines JSON")
        return 1
    return command_verify(args.verify_slug, args.live or args.workspace)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
