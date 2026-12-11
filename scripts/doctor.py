#!/usr/bin/env python3
"""The gate for this repository.

Every skill in `skills/` must be portable before it is pushed: no absolute path
from one machine, no secret, no personal shortcut, and a frontmatter name that
matches its folder. Run it by hand, or let CI run it on every push.

    python3 scripts/doctor.py [--quiet]

Exit codes: 0 clean, 1 at least one failure.
"""

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
README = ROOT / "README.md"

MAX_FILES = 200
MAX_BYTES = 10 * 1024 * 1024
TEXT_SUFFIXES = {".md", ".py", ".json", ".yml", ".yaml", ".sh", ".txt", ".toml"}
SKIP_NAMES = {"LICENSE", "LICENSE.txt"}

KEBAB = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

# A path that only exists on the machine it was written on.
HOST_PATHS = [
    (re.compile(r"/Users/[A-Za-z0-9._-]+"), "macOS home path"),
    (re.compile(r"/home/[A-Za-z0-9._-]+"), "Linux home path"),
    (re.compile(r"/data/[A-Za-z0-9._-]+"), "mounted data path"),
    (re.compile(r"/mnt/[A-Za-z0-9._-]+"), "mounted volume"),
    (re.compile(r"/private/[A-Za-z0-9._-]+"), "macOS private path"),
    (re.compile(r"\b[A-Za-z]:\\\\"), "Windows drive path"),
    (re.compile(r"192\.168\.\d{1,3}\.\d{1,3}"), "private network address"),
    (re.compile(r"\b100\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"), "tailnet address"),
]

SECRETS = [
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), "GitHub token"),
    (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "GitHub fine-grained token"),
    (re.compile(r"sk-[A-Za-z0-9_-]{20,}"), "API key"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "AWS access key"),
    (re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"), "Slack token"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private key"),
    (re.compile(r"(?i)\b(api[_-]?key|secret|token|password)\b\s*[:=]\s*"
                r"[\"'][^\"'\s]{12,}[\"']"), "inline credential"),
]

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


class Report:
    def __init__(self):
        self.failures = 0
        self.checked = 0

    def ok(self, name, note=""):
        print(f"ok    {name}" + (f": {note}" if note else ""))

    def fail(self, name, note):
        self.failures += 1
        print(f"FAIL  {name}: {note}")


def frontmatter(text):
    """Return the frontmatter as a dict of simple `key: value` lines."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    out = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        if not line.strip() or line.startswith((" ", "\t")):
            continue
        key, sep, value = line.partition(":")
        if sep:
            out[key.strip()] = value.strip().strip("\"'")
    return None


def text_files(skill):
    for path in sorted(skill.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.name in SKIP_NAMES:
            continue
        if path.suffix.lower() in TEXT_SUFFIXES:
            yield path


def check_skill(report, skill, readme_text):
    name = skill.name
    report.checked += 1
    skill_md = skill / "SKILL.md"

    if not skill_md.is_file():
        report.fail(name, "no SKILL.md")
        return

    if not KEBAB.match(name):
        report.fail(name, "folder name is not kebab-case")

    meta = frontmatter(skill_md.read_text(encoding="utf-8"))
    if meta is None:
        report.fail(name, "SKILL.md has no closed --- frontmatter block")
        return

    declared = meta.get("name", "")
    if not declared:
        report.fail(name, "frontmatter has no name")
    elif declared != name:
        report.fail(name, f"frontmatter name '{declared}' does not match folder")

    description = meta.get("description", "")
    if len(description) < 40:
        report.fail(name, "description is missing or shorter than 40 characters")
    elif len(description) > 600:
        report.fail(name, "description is longer than 600 characters")

    body = skill_md.read_text(encoding="utf-8")
    if not body.split("---", 2)[-1].strip():
        report.fail(name, "SKILL.md body is empty")

    files = [p for p in skill.rglob("*") if p.is_file()]
    if len(files) > MAX_FILES:
        report.fail(name, f"{len(files)} files, limit {MAX_FILES}")
    total = sum(p.stat().st_size for p in files)
    if total > MAX_BYTES:
        report.fail(name, f"{total // 1024} KB, limit {MAX_BYTES // 1024} KB")
    for path in files:
        if path.name in {"config.json", ".env"}:
            report.fail(name, f"{path.relative_to(skill)} must not be committed")
        if path.name in {"directives.md", "standing-directives.md"}:
            report.fail(name, f"{path.relative_to(skill)}: household rules live on "
                              "the host, never in this repository")

    if (skill / "scripts" / "apply_directives.py").is_file():
        if not (skill / "references" / "directives-schema.md").is_file():
            report.fail(name, "apply_directives.py without references/directives-schema.md")

    for path in text_files(skill):
        rel = path.relative_to(skill)
        content = path.read_text(encoding="utf-8", errors="replace")
        for pattern, label in HOST_PATHS:
            hit = pattern.search(content)
            if hit:
                report.fail(name, f"{rel}: {label} '{hit.group(0)}'")
                break
        for pattern, label in SECRETS:
            hit = pattern.search(content)
            if hit:
                report.fail(name, f"{rel}: possible {label}")
                break
        if path.name not in {"SKILL.md", "README.md"}:
            hit = EMAIL.search(content)
            if hit:
                report.fail(name, f"{rel}: email address '{hit.group(0)}'")

    example = skill / "config.example.json"
    setup = skill / "scripts" / "setup.py"
    if example.is_file():
        try:
            json.loads(example.read_text(encoding="utf-8"))
        except ValueError as exc:
            report.fail(name, f"config.example.json is not valid JSON: {exc}")
        if not setup.is_file():
            report.fail(name, "config.example.json without scripts/setup.py")
    if setup.is_file():
        if "## Setup" not in body:
            report.fail(name, "scripts/setup.py without a '## Setup' section")
        if not example.is_file():
            report.fail(name, "scripts/setup.py without config.example.json")

    if readme_text and f"skills/{name}/SKILL.md" not in readme_text:
        report.fail(name, "no catalog row in README.md")

    report.ok(name)


def main(argv):
    quiet = "--quiet" in argv
    report = Report()

    if not SKILLS.is_dir():
        print("FAIL  skills/: directory missing")
        return 1
    if (ROOT / "SKILL.md").exists():
        report.fail("root", "remove the root SKILL.md; it shadows nested skills")

    readme_text = README.read_text(encoding="utf-8") if README.is_file() else ""

    folders = sorted(p for p in SKILLS.iterdir() if p.is_dir() and not p.name.startswith("."))
    if not folders:
        print("FAIL  skills/: no skill folders")
        return 1
    for skill in folders:
        check_skill(report, skill, readme_text)

    if not quiet or report.failures:
        print()
    if report.failures:
        print(f"{report.failures} failure(s) across {report.checked} skill(s)")
        return 1
    print(f"clean: {report.checked} skill(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
