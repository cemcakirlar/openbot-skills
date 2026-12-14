#!/usr/bin/env python3
"""Scaffold a new skill so the folder shape is copied, not remembered.

    python3 scripts/new_skill.py <slug> --description "..."          # plain skill
    python3 scripts/new_skill.py <slug> --description "..." --setup  # needs host values
    python3 scripts/new_skill.py <slug> --description "..." --dry-run

The output is deterministic: the same arguments produce the same bytes. An
existing folder is never overwritten, and the catalog row is inserted once.

Exit codes: 0 written, 1 error, bad arguments or an existing folder.
"""

import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
README = ROOT / "README.md"
KEBAB = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

SKILL_MD = """---
name: {slug}
description: "{description}"
---

# {title}

Outcome: one sentence on what is true after this skill has run.

## When to use

- Replace this with the situation that triggers the skill.
- Replace this with the situation where it must not be used.

## Procedure

1. Replace this with the first action, in the order it happens.
2. Continue until the outcome above is true.
3. Keep each step one action, so a failure names the step that broke.

## Setup

This skill needs values that exist on one machine only.

```bash
python3 scripts/setup.py
```

Exit codes: 0 configured, 2 one answer needed, 1 error. The config is written
to `~/.config/openbot-skills/{slug}.json`, never inside this folder, and
`OPENBOT_SKILLS_CONFIG` overrides the location.

## Failure paths

- No config: print the setup command and exit 2, never guess a value.
- Replace this with the failure this skill must refuse, and its exit code.

## Done means

Replace this with the evidence a reader can check without trusting the agent.
"""

CONFIG_PY = '''"""Per-host configuration for this skill.

The config file lives outside the skill folder, so installing a new revision
never erases it:

    ~/.config/openbot-skills/<slug>.json

Override the location with OPENBOT_SKILLS_CONFIG. Values are never guessed: a
missing file is reported, not filled in.
"""

import json
import os
import pathlib

SLUG = "{slug}"

DEFAULTS = {{
    # A key this host must supply, with the value a fresh install can assume.
}}


class ConfigMissing(Exception):
    pass


def config_root():
    """%APPDATA% on Windows, then $XDG_CONFIG_HOME, then ~/.config."""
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
    return config_root() / f"{{SLUG}}.json"


def load():
    path = config_path()
    if not path.is_file():
        raise ConfigMissing(str(path))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ConfigMissing(f"{{path}} is not valid JSON: {{exc}}")
    merged = dict(DEFAULTS)
    merged.update({{k: v for k, v in data.items() if v}})
    return merged


def save(values):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, indent=2) + "\\n", encoding="utf-8")
    return path
'''

SETUP_PY = '''#!/usr/bin/env python3
"""Configure this skill on this host.

Probe first, ask second. Replace `probe()` with what this machine can report by
itself; every key it cannot fill is asked once and stored outside the skill
folder.

    python3 scripts/setup.py
    python3 scripts/setup.py --set key=value

Exit 0 configured, 2 one answer needed, 1 error.
"""

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402


def probe():
    """Return the values this host reports without asking. Never guess."""
    found = {}
    return found


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    values = probe()
    for pair in args.set:
        key, sep, value = pair.partition("=")
        if not sep or not key:
            print(f"error: --set expects key=value, got {pair!r}")
            return 1
        values[key] = value

    missing = [key for key in config.DEFAULTS if not values.get(key)]
    if missing:
        key = missing[0]
        print(f"ASK: what is `{key}` on this machine? "
              f"Run: python3 scripts/setup.py --set {key}=<value>")
        return 2

    path = config.save(values)
    if args.json:
        print(json.dumps({"config": str(path), "values": values}))
    else:
        print(f"configured {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
'''

EXAMPLE = """{
}
"""

ROW = "| [{slug}](skills/{slug}/SKILL.md) | {description} | {setup} |\n"


def title_of(slug):
    return slug.replace("-", " ").capitalize()


def catalog_row(slug, description, needs_setup):
    setup = "needs one host value" if needs_setup else "none"
    return ROW.format(slug=slug, description=description, setup=setup)


def insert_row(text, row, slug):
    """Insert the catalog row in alphabetical order, once."""
    if f"skills/{slug}/SKILL.md" in text:
        return text
    lines = text.splitlines(keepends=True)
    try:
        start = next(i for i, line in enumerate(lines) if line.startswith("| Skill |"))
    except StopIteration:
        return text + "\n" + row
    end = start + 2
    while end < len(lines) and lines[end].startswith("|"):
        end += 1
    block = lines[start:end]
    rows = block[2:]
    rows.append(row)
    rows.sort(key=lambda line: line.split("](")[0].lower())
    return "".join(lines[:start] + block[:2] + rows + lines[end:])


def write(path, text, dry_run):
    if dry_run:
        print(f"would write {path.relative_to(ROOT)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT)}")


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("slug")
    parser.add_argument("--description", required=True)
    parser.add_argument("--setup", action="store_true",
                        help="add config.example.json, scripts/config.py and scripts/setup.py")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    slug = args.slug.strip()
    description = args.description.strip()
    if not KEBAB.match(slug):
        print(f"error: {slug!r} is not kebab-case")
        return 1
    if not 40 <= len(description) <= 500:
        print("error: description must be 40 to 500 characters")
        return 1
    if '"' in description:
        print('error: description cannot contain a double quote')
        return 1
    folder = SKILLS / slug
    if folder.exists():
        print(f"error: {folder.relative_to(ROOT)} already exists; edit it instead")
        return 1

    body = SKILL_MD.format(slug=slug, description=description, title=title_of(slug))
    if not args.setup:
        # A skill without host values must not advertise a setup step.
        start = body.index("## Setup")
        end = body.index("## Failure paths")
        body = body[:start] + body[end:]

    readme = README.read_text(encoding="utf-8")
    updated = insert_row(readme, catalog_row(slug, description, args.setup), slug)

    write(folder / "SKILL.md", body, args.dry_run)
    if args.setup:
        write(folder / "config.example.json", EXAMPLE, args.dry_run)
        write(folder / "scripts" / "config.py", CONFIG_PY.format(slug=slug), args.dry_run)
        write(folder / "scripts" / "setup.py", SETUP_PY, args.dry_run)
    if updated != readme:
        write(README, updated, args.dry_run)

    if not args.dry_run:
        print()
        print("next: fill the sections, then python3 scripts/doctor.py")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
