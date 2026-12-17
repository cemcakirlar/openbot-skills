#!/usr/bin/env python3
"""The shape gate for this skill folder.

Checks the things a reader would otherwise have to trust: the front page stays
thin, every path it names exists, every module is reachable from an entry point,
the declared state is well formed, and the folder carries no secret and no
absolute path from one machine.

    python3 scripts/gate.py [--quiet]

Exit codes: 0 prints SHAPE OK, 1 prints one problem per line.
"""

import json
import pathlib
import re
import sys

SKILL = pathlib.Path(__file__).resolve().parent.parent
FRONT = SKILL / "SKILL.md"
MAX_FRONT_LINES = 110
MAX_DESC_CHARS = 400
LANES = {"host", "owner"}
SECRET_TEXT = re.compile(r"(?i)\b(?:api[_-]?key|token|password|secret)\b\s*[:=]\s*[\"']?[A-Za-z0-9/+_-]{16,}")
SECRET_CODE = re.compile(r"(?i)\b(?:api[_-]?key|token|password|secret)\s*=\s*['\"][A-Za-z0-9/+_-]{20,}['\"]")
ABS = re.compile(r"(?<![\w./~{-])(/(?:data|home|Users|srv|opt|mnt|var)/[^\s`'\")\]]*)")
BACKTICK = re.compile(r"`([^`\n]+)`")

problems = []


def fail(message):
    problems.append(message)


def frontmatter(text):
    if not text.startswith("---"):
        fail("SKILL.md does not start with frontmatter")
        return {}
    block = text.split("---")[1]
    data = {}
    for line in block.splitlines():
        key, sep, value = line.partition(":")
        if sep:
            data[key.strip()] = value.strip().strip('"')
    return data


def check_front(text):
    meta = frontmatter(text)
    if meta.get("name") != SKILL.name:
        fail(f"frontmatter name {meta.get('name')!r} does not match folder {SKILL.name!r}")
    if not meta.get("description"):
        fail("frontmatter has no description")
    elif len(meta["description"]) > MAX_DESC_CHARS:
        fail(f"description is {len(meta['description'])} characters, over {MAX_DESC_CHARS}")
    lines = text.splitlines()
    if len(lines) > MAX_FRONT_LINES:
        fail(f"front page is {len(lines)} lines, over {MAX_FRONT_LINES}; move a step to references/")
    for token in BACKTICK.findall(text):
        token = token.strip()
        if "/" not in token or token.startswith(("http", "~", "{", "-")):
            continue
        if token.endswith("/"):
            target = SKILL / token
            if not target.is_dir():
                fail(f"front page names a folder that does not exist: {token}")
            continue
        target = SKILL / token
        if target.exists():
            continue
        if (SKILL / token).parent.exists() and " " not in token:
            fail(f"front page names a file that does not exist: {token}")


def check_references():
    folder = SKILL / "references"
    if not folder.is_dir():
        return
    front = FRONT.read_text(encoding="utf-8")
    for page in sorted(folder.glob("*.md")):
        if page.name not in front:
            fail(f"references/{page.name} is named nowhere on the front page")


def check_modules():
    scripts = SKILL / "scripts"
    sources = {path.stem: path.read_text(encoding="utf-8") for path in scripts.glob("*.py")}
    sources.update({path.stem: path.read_text(encoding="utf-8")
                    for path in (scripts / "verbs").glob("*.py")})
    reachable = {"host", "setup"}
    changed = True
    while changed:
        changed = False
        for name in list(reachable):
            text = sources.get(name, "")
            for imported in re.findall(r"^\s*(?:import|from)\s+([a-zA-Z_][\w]*)", text, re.M):
                if imported in sources and imported not in reachable:
                    reachable.add(imported)
                    changed = True
    front = FRONT.read_text(encoding="utf-8")
    for name in sources:
        if name in reachable:
            continue
        # A gate is run by a person or by CI, never imported, so it is reachable
        # when the front page names it.
        if f"scripts/{name}.py" in front:
            continue
        fail(f"scripts/{name}.py is not reachable from host.py or setup.py")


def check_state():
    path = SKILL / "state" / "declared.json"
    if not path.is_file():
        fail("state/declared.json is missing")
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        fail(f"state/declared.json is not valid JSON: {exc}")
        return
    if not isinstance(data.get("version"), int):
        fail("declared state has no integer version")
    import state as state_module

    seen = set()
    for group, _kind in state_module.GROUPS:
        for item in data.get(group, []):
            name = item.get("id")
            if not name:
                fail(f"{group}: an item has no id")
                continue
            if name in seen:
                fail(f"duplicate id {name}")
            seen.add(name)
            if item.get("lane") not in LANES:
                fail(f"{name}: lane {item.get('lane')!r} is not one of {sorted(LANES)}")
            if "from" in item and "paths" in group and item["from"] not in ("agents_root", "shared_root"):
                fail(f"{name}: from {item['from']!r} is not a documented config key")
            if group == "dashboard" and item.get("kind") not in ("page", "content"):
                fail(f"{name}: dashboard kind {item.get('kind')!r} is not page or content")
            if group == "dashboard" and item.get("kind") == "page" and not item.get("title"):
                fail(f"{name}: a dashboard check needs the exact page title")
            if group == "history" and not isinstance(item.get("max_age_hours"), (int, float)):
                fail(f"{name}: max_age_hours must be a number")
            if group == "openbot" and item.get("kind") not in ("chat_store",):
                fail(f"{name}: openbot kind {item.get('kind')!r} is not known")
    for entry in data.get("system_folders", []):
        if not entry.get("name"):
            fail("system_folders: an entry names no folder")
        if not entry.get("why"):
            fail(f"system_folders: {entry['name']} has no reason, so the exception is silent")
    example = SKILL / "config.example.json"
    if not example.is_file():
        fail("config.example.json is missing")
        return
    try:
        shown = json.loads(example.read_text(encoding="utf-8"))
    except ValueError as exc:
        fail(f"config.example.json is not valid JSON: {exc}")
        return
    sys.path.insert(0, str(SKILL / "scripts"))
    import config

    for key in shown:
        if key not in config.KEYS:
            fail(f"config.example.json shows a key the skill does not read: {key}")
    for entry in shown.get("repos", []):
        for field in ("id", "path", "remote"):
            if not entry.get(field):
                fail(f"config.example.json: a repo has no {field}")
        scope = entry.get("scope", "host")
        if scope not in ("host", "agent"):
            fail(f"config.example.json: repo scope {scope!r} is not host or agent")
        if scope == "agent" and "{me_folder}" not in str(entry.get("path", "")):
            fail("config.example.json: an agent-scoped repo needs {me_folder} in its path, "
                 "or nothing tells it apart from the other workspaces")
    for text in _strings(shown):
        for name in re.findall(r"\{(\w+)\}", text):
            if name not in config.TOKENS and name not in config.IDENTITY_TOKENS:
                fail(f"config.example.json: {text} fills {{{name}}}, which is not a token this skill knows")


def _strings(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str):
        yield value


def check_portable():
    for path in sorted(SKILL.rglob("*")):
        if not path.is_file() or path.suffix not in {".md", ".py", ".json", ".sh"}:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        rel = path.relative_to(SKILL)
        for match in ABS.finditer(text):
            fail(f"{rel}: absolute path from one machine: {match.group(1)}")
        pattern = SECRET_CODE if path.suffix == ".py" else SECRET_TEXT
        for match in pattern.finditer(text):
            fail(f"{rel}: looks like a secret: {match.group(0)[:40]}")


def check_journal():
    """A record of last week must survive a new revision of this folder."""
    sys.path.insert(0, str(SKILL / "scripts"))
    import journal

    history = journal.path().resolve()
    if SKILL.resolve() in history.parents:
        fail(f"the verify history is written inside the skill folder: {history}")
    if not isinstance(journal.MAX_RECORDS, int) or journal.MAX_RECORDS < 1:
        fail("journal.MAX_RECORDS must be a positive integer")
    if not str(history).endswith(journal.FILE):
        fail(f"the verify history is not named {journal.FILE}")


def check_runner():
    runner = SKILL / "bin" / "hm"
    if not runner.is_file():
        fail("bin/hm is missing")
        return
    if not runner.stat().st_mode & 0o111:
        fail("bin/hm is not executable")


def main(argv):
    if SKILL.name != "host-manager":
        fail(f"this gate belongs to host-manager, not {SKILL.name}")
    check_front(FRONT.read_text(encoding="utf-8"))
    check_references()
    check_modules()
    check_state()
    check_journal()
    check_portable()
    check_runner()
    if problems:
        for problem in problems:
            print(problem)
        return 1
    if "--quiet" not in argv:
        print("SHAPE OK")
    return 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.exit(main(sys.argv[1:]))
