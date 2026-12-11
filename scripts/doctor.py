#!/usr/bin/env python3
"""The gate for this repository.

Every skill in `skills/` must be portable before it is pushed: no absolute path
from one machine, no secret, no personal shortcut, and a frontmatter name that
matches its folder. Run it by hand, or let CI run it on every push.

    python3 scripts/doctor.py [--quiet] [--fast]

--fast skips the isolated setup run, for a quick edit loop. CI runs the full
check. Exit codes: 0 clean, 1 at least one failure.
"""

import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
README = ROOT / "README.md"

MAX_FILES = 200
MAX_BYTES = 10 * 1024 * 1024
MAX_SETUP_SECONDS = 20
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


def script_files(skill):
    scripts = skill / "scripts"
    if not scripts.is_dir():
        return []
    return sorted(p for p in scripts.rglob("*.py") if "__pycache__" not in p.parts)


def check_syntax(report, skill):
    """A skill that cannot be imported was never run on any machine."""
    for path in script_files(skill):
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        except SyntaxError as exc:
            report.fail(skill.name, f"{path.name}: syntax error on line {exc.lineno}")


def check_setup_contract(report, skill):
    """The rules the setup section promises, checked in the code that implements it."""
    name = skill.name
    setup = skill / "scripts" / "setup.py"
    if not setup.is_file():
        return
    scripts = script_files(skill)
    joined = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in scripts)
    if "OPENBOT_SKILLS_CONFIG" not in joined:
        report.fail(name, "scripts never read OPENBOT_SKILLS_CONFIG, so no host can "
                          "point the config elsewhere")
    if "ASK:" not in joined:
        report.fail(name, "no 'ASK:' line: a value that cannot be probed is guessed "
                          "or crashes instead of being asked")
    doc = setup.read_text(encoding="utf-8", errors="replace")
    doc = doc.split('"""')[1] if doc.count('"""') >= 2 else ""
    if not re.search(r"(?i)exit\s+(codes?\s+)?0", doc):
        report.fail(name, "setup.py docstring does not document its exit codes")


def tree_signature(folder):
    """Path, size and hash of every file, so a setup run can be compared."""
    out = {}
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        data = path.read_bytes()
        out[str(path.relative_to(folder))] = (len(data), hashlib.sha256(data).hexdigest())
    return out


def check_setup_side_effects(report, skill):
    """Run setup with an isolated config and prove it wrote nothing into the skill.

    A config inside the skill folder is erased by the next update, which turns one
    broken install into a silent one. Running it is the only honest check.
    """
    name = skill.name
    setup = skill / "scripts" / "setup.py"
    if not setup.is_file():
        return
    before = tree_signature(skill)
    env = dict(os.environ)
    with tempfile.TemporaryDirectory() as tmp:
        env["OPENBOT_SKILLS_CONFIG"] = str(pathlib.Path(tmp) / f"{name}.json")
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        try:
            subprocess.run([sys.executable, str(setup)], cwd=str(skill), env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=MAX_SETUP_SECONDS)
        except subprocess.TimeoutExpired:
            report.fail(name, f"setup.py did not finish in {MAX_SETUP_SECONDS}s")
            return
        except OSError as exc:
            report.fail(name, f"setup.py could not run: {exc}")
            return
    after = tree_signature(skill)
    new = sorted(set(after) - set(before))
    changed = sorted(k for k in before if k in after and before[k] != after[k])
    if new or changed:
        detail = ", ".join((new + changed)[:3])
        report.fail(name, f"setup.py wrote inside the skill folder: {detail}. "
                          "The config belongs outside it.")


def check_skill(report, skill, readme_text, run_setup=True):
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

    check_syntax(report, skill)
    check_setup_contract(report, skill)
    if run_setup:
        check_setup_side_effects(report, skill)

    if readme_text and f"skills/{name}/SKILL.md" not in readme_text:
        report.fail(name, "no catalog row in README.md")

    report.ok(name)


def main(argv):
    quiet = "--quiet" in argv
    run_setup = "--fast" not in argv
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
        check_skill(report, skill, readme_text, run_setup)

    if not quiet or report.failures:
        print()
    if report.failures:
        print(f"{report.failures} failure(s) across {report.checked} skill(s)")
        return 1
    print(f"clean: {report.checked} skill(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
