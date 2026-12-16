#!/usr/bin/env python3
"""The gate for this repository.

Every skill in `skills/` must be portable before it is pushed: no absolute path
from one machine, no command that only one operating system has, no secret, no
personal shortcut, and a frontmatter name that matches its folder. Run it by
hand, or let CI run it on every push.

    python3 scripts/doctor.py [--quiet] [--fast]

--fast skips the isolated setup run, for a quick edit loop. CI runs the full
check. Exit codes: 0 clean, 1 at least one failure.
"""

import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import uuid

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
README = ROOT / "README.md"
FIXTURES = ROOT / "tests"

MAX_FILES = 200
MAX_BYTES = 10 * 1024 * 1024
MAX_SETUP_SECONDS = 20
MAX_PER_FILE = 6
MAX_DESCRIPTION = 500
ALLOWED_META = {"name", "description", "example-prompt"}
TEXT_SUFFIXES = {".md", ".py", ".json", ".yml", ".yaml", ".sh", ".txt", ".toml"}
SKIP_NAMES = {"LICENSE", "LICENSE.txt"}

KEBAB = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

# A path passes only when it is relative, starts with ~, or reaches the machine
# through an environment variable or a key declared in config.example.json.
# Everything else names one machine, so it fails. An allowlist can be finished;
# a list of machines cannot.
URL = re.compile(r"https?://\S+")
DEV_NULL = re.compile(r"/dev/null\b")
SHEBANG = re.compile(r"^\s*#!")
SHEBANG_ENV = re.compile(r"^#!\s*/usr/bin/env\s+\S+")
TMP_PATH = re.compile(r"/tmp\b|/var/tmp\b|/private/tmp\b")
ENV_PREFIX = re.compile(r"^(\$[A-Za-z_][A-Za-z0-9_]*|%[A-Za-z_][A-Za-z0-9_]*%)")

# The old per-user skill folders and temp env vars are gone for good. No skill
# config, state, procedure or script may point at them, not even as a fallback.
LEGACY_PATHS = [
    (re.compile(r"[^\s`'\"()<>]*\.config[/\\]openbot-skills[^\s`'\")\]]*"),
     "legacy skill config folder; use <Shared>/openbot-config"),
    (re.compile(r"[^\s`'\"()<>]*\.local[/\\]state[/\\]openbot-skills[^\s`'\")\]]*"),
     "legacy skill state folder; use <Shared>/openbot-config/state"),
    (re.compile(r"%APPDATA%|%LOCALAPPDATA%|%TEMP%|%TMP%|\$XDG_CONFIG_HOME|"
                r"\$XDG_STATE_HOME|\$TMPDIR|\bXDG_CONFIG_HOME\b|\bXDG_STATE_HOME\b|"
                r"\bAPPDATA\b|\bLOCALAPPDATA\b"),
     "user-folder env var outside the shared config contract"),
    (re.compile(r"openbot-config[/\\](?:config[/\\]|state[/\\]|temp[/\\]|directives\.md)"),
     "retired flat openbot-config layout; use openbot-config/skills/<slug>/ or host/"),
]
TEMP_CALLS = re.compile(
    r"\btempfile\b|\bmkdtemp\b|\bTemporaryDirectory\b|\bgettempdir\b|"
    r"\bTMPDIR\b|\bNamedTemporaryFile\b|\bTemporaryFile\b"
)

# The lookbehind may only skip what makes a token relative: a word character,
# a dot (./x and ../x), a slash, a backslash, or an environment sigil. Written in
# backticks or inside a Python string is how real skill text spells a path, so a
# quote or a bracket must not hide one.
PATH_PATTERNS = [
    (re.compile(r"(?<!\w)([A-Za-z]:[\\/][^\s`'\")\]]*)"), "Windows drive path"),
    (re.compile(r"(\\\\[A-Za-z0-9._$-]+\\[^\s`'\")\]]*)"), "UNC path"),
    (re.compile(r"(?<![\w./\\~%$*?])(/[A-Za-z0-9._~%$-][^\s`'\")\]]*)"),
     "absolute path"),
]

# A path on a machine starts at a top-level root. A fixed list of roots is closed;
# a list of machines is not. Anything else is an HTTP route, a slash command or a
# placeholder, and the reader knows what it is.
ROOTS = {
    "usr", "etc", "var", "opt", "srv", "mnt", "media", "home", "root", "tmp",
    "private", "Users", "Volumes", "data", "dev", "proc", "sys", "run", "boot",
    "lib", "lib64", "snap", "nix", "bin", "sbin", "System", "Library",
    "Applications", "app", "workspace",
}
PATTERN_META = re.compile(r"[\\^$\[\]()*+?{}|]")
# app and workspace are roots in a container, and also the first word of a web
# route. A method right before the token says which one this is.
ROUTE_PREFIX = re.compile(r"(?i)\b(?:GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+$")

ADDRESSES = [
    (re.compile(r"(?<![\d.])192\.168\.\d{1,3}\.\d{1,3}(?![\d.])"), "private network address"),
    (re.compile(r"(?<![\d.])100\.\d{1,3}\.\d{1,3}\.\d{1,3}(?![\d.])"), "tailnet address"),
]

# A command that only one operating system has. The fix belongs in scripts/,
# behind platform.system(), or in the sentence that names the platform.
COMMANDS = [
    (re.compile(r"\bTZ=\S"), "TZ= prefix is POSIX only", "set the zone in the config"),
    (re.compile(r"\bexport\s+[A-Za-z_][A-Za-z0-9_]*="), "export NAME= is POSIX only",
     "read the value from the config"),
    (re.compile(r"\bchmod\s+[0-7ugoaxX+][0-7ugoaxX+t]*\s"), "chmod is POSIX only",
     "call the script with this host's interpreter"),
    (re.compile(r"\bbash\s+\S+\.sh\b"), "bash is POSIX only",
     "run the script with python3 or name the platform"),
    (re.compile(r"\bsetsid\b|\bnohup\b"), "setsid/nohup are POSIX only",
     "start the job from python"),
    (re.compile(r"(?<![\w/<>])/tmp/|(?<![\w/<>])/var/tmp/"), "/tmp is POSIX only",
     "use tempfile inside scripts/"),
]
# A line that already says where it applies is guidance, not an assumption.
OS_LINE = re.compile(r"(?i)\b(linux|windows|macos|os x|unix|posix|platform|optional|"
                     r"elsewhere|host's python)\b")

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

# The one place a host mount may be named, and it has to name its config key:
#     allow /data/OpenBot/Shared  key OPENBOT_DATA_HOME  why fleet drop folder
ALLOW = re.compile(r"^\s*allow\s+(\S+)\s+key\s+([A-Za-z0-9_]+)\s+why\s+(.+?)\s*$")
FIXTURE = re.compile(r"^expect\s{2}([vx])\s{2}(.+?)\s*$")


class Report:
    def __init__(self):
        self.failures = 0
        self.checked = 0
        self.fixtures = 0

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


def path_findings(line, allowances=()):
    """Every host-specific path on one line, in the order it appears.

    `allowances` are (prefix, config key) pairs from references/host-paths.md,
    whose key has already been checked against config.example.json.
    """
    if SHEBANG.match(line):
        return [] if SHEBANG_ENV.match(line) else [("absolute path", line.strip())]

    text = URL.sub("", line)
    out = []
    for pattern, label in LEGACY_PATHS:
        match = pattern.search(text)
        if match:
            out.append((match.group(0), label))
    if TMP_PATH.search(text):
        token = TMP_PATH.search(text).group(0)
        out.append((token, "a temp path is POSIX only, use tempfile inside scripts/"))
    if DEV_NULL.search(text):
        out.append(("/dev/null", "read os.devnull inside scripts/"))
    for pattern, label in PATH_PATTERNS:
        for match in pattern.finditer(text):
            token = match.group(1).rstrip(".,;:")
            if token.startswith("~") or ENV_PREFIX.match(token):
                continue
            if label == "UNC path" and token.count("\\\\") >= 2:
                continue  # a JSON-escaped pair of backslashes is a subfolder, not a share
            if label == "absolute path":
                if PATTERN_META.search(token):
                    continue  # a regex or a route carries a metacharacter
                first = token.split("/")[1] if token.count("/") >= 1 else ""
                if first not in ROOTS:
                    continue  # /prompt and /multi-agent are routes, not host paths
                if ROUTE_PREFIX.search(text[:match.start()][-10:]):
                    continue  # GET /app/dashboard is a route, not a container root
            if any(token.startswith(prefix) for prefix, _ in allowances):
                continue
            out.append((token, f"{label}: keep it relative, start it with ~, read it "
                                "from a config key, or declare the mount in "
                                "references/host-paths.md"))
    for pattern, label in ADDRESSES:
        match = pattern.search(text)
        if match:
            out.append((match.group(0), label))
    return out


def command_findings(line):
    """A command in the text that only one operating system provides."""
    if OS_LINE.search(line):
        return []
    out = []
    for pattern, label, fix in COMMANDS:
        match = pattern.search(line)
        if match:
            out.append((match.group(0).strip(), f"{label}: {fix}"))
    return out


def host_allowances(report, skill):
    """Read references/host-paths.md, and refuse an allowance with no live key."""
    path = skill / "references" / "host-paths.md"
    if not path.is_file():
        return []
    keys = set()
    example = skill / "config.example.json"
    if example.is_file():
        try:
            keys = set(json.loads(example.read_text(encoding="utf-8")))
        except ValueError:
            keys = set()
    out = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        match = ALLOW.match(line)
        if not match:
            continue
        prefix, key, _why = match.groups()
        if key not in keys:
            report.fail(skill.name, f"references/host-paths.md:{lineno}: key '{key}' "
                                    "is not in config.example.json, so the allowance "
                                    "is a blocklist line with a comment")
            continue
        out.append((prefix, key))
    return out


def check_config_location(report, skill):
    """Every skill stores its config in the shared OpenBot config tree."""
    config = skill / "scripts" / "config.py"
    if not config.is_file():
        return
    text = config.read_text(encoding="utf-8", errors="replace")
    missing = [name for name in ("OPENBOT_SKILLS_HOME", "OPENBOT_SHARED_DIR",
                                 "OPENBOT_HOME", "openbot-config")
               if name not in text]
    if missing:
        report.fail(skill.name, "scripts/config.py must resolve the shared config root "
                                "via " + ", ".join(missing))
    folders = [name for name in ('"skills"', '"host"', '"config.json"',
                                 '"state"', '"temp"', '"manifest.json"')
               if name not in text]
    if folders:
        report.fail(skill.name, "scripts/config.py must keep config, state, temp and "
                                "manifest in skills/<slug>/ or host/ ("
                                + ", ".join(folders) + " missing)")
    if f'SLUG = "{skill.name}"' not in text:
        report.fail(skill.name, "scripts/config.py must set "
                                f'SLUG = "{skill.name}"')


def check_temp_usage(report, skill):
    """Scratch work belongs under the shared config temp root, never system temp."""
    for path in script_files(skill):
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), 1):
            match = TEMP_CALLS.search(line)
            if match:
                report.fail(skill.name, f"scripts/{path.name}:{lineno}: '{match.group(0)}' "
                                        "- use the skill's temp_root() under "
                                        "openbot-config/skills/<slug>/temp")
                break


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
    if "OPENBOT_SKILLS_HOME" not in joined:
        report.fail(name, "scripts never resolve OPENBOT_SKILLS_HOME under the shared "
                          "openbot-config root")
    if "ASK:" not in joined:
        report.fail(name, "no 'ASK:' line: a value that cannot be probed is guessed "
                          "or crashes instead of being asked")
    if "manifest.json" not in joined or "routine_patterns" not in joined:
        report.fail(name, "scripts never write manifest.json with routine_patterns, "
                          "so uninstall cannot know what setup owns")
    setup_text = setup.read_text(encoding="utf-8", errors="replace")
    if "--shared-root" not in setup_text:
        report.fail(name, "setup.py never accepts --shared-root, so an ambiguous or "
                          "missing OpenBot root cannot be answered")
    doc = setup_text.split('"""')[1] if setup_text.count('"""') >= 2 else ""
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


def gate_temp_base():
    """Where the gate's own isolated setup runs live.

    Under the shared config tree on a real OpenBot host, so the repo never
    touches system temp. CI sets OPENBOT_SKILLS_HOME; a checkout without an
    OpenBot root falls back to a gitignored folder beside the repo.
    """
    env = os.environ.get("OPENBOT_SKILLS_HOME")
    if env:
        return pathlib.Path(env).expanduser() / "host" / "temp" / "doctor"
    shared = os.environ.get("OPENBOT_SHARED_DIR")
    if shared:
        return pathlib.Path(shared).expanduser() / "openbot-config" / "host" / "temp" / "doctor"
    for start in (pathlib.Path.cwd(), ROOT):
        current = start.resolve()
        for folder in (current, *current.parents):
            if (folder / "Agents").is_dir() and (folder / "Shared").is_dir():
                return folder / "Shared" / "openbot-config" / "host" / "temp" / "doctor"
    return ROOT / ".doctor-tmp"


def check_setup_side_effects(report, skill):
    """Run setup with an isolated Shared tree and prove where it writes.

    A config inside the skill folder is erased by the next update, and a config
    in a per-user folder survives deleting the shared root. Running setup in an
    isolated tree with a fake HOME proves neither can happen.
    """
    name = skill.name
    setup = skill / "scripts" / "setup.py"
    if not setup.is_file():
        return
    before = tree_signature(skill)
    base = gate_temp_base()
    run_root = base / f"setup-{name}-{uuid.uuid4().hex[:8]}"
    shared_config = run_root / "openbot-config"
    fake_home = run_root / "home"
    shared_config.mkdir(parents=True, exist_ok=True)
    fake_home.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    for key in ("OPENBOT_SKILLS_CONFIG", "OPENBOT_SKILLS_STATE", "OPENBOT_SHARED_DIR",
                "OPENBOT_HOME", "OPENBOT_SKILLS_HOME", "OPENBOT_CONFIG_DIR",
                "OPENBOT_AGENTS_ROOT", "OPENBOT_DB"):
        env.pop(key, None)
    env["HOME"] = str(fake_home)
    env["OPENBOT_SKILLS_HOME"] = str(shared_config)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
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
        stray = []
        for path in sorted(run_root.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(run_root)
            if rel.parts[0] != "openbot-config":
                stray.append(str(rel))
            elif rel.parts[1:2] == ("skills",):
                if len(rel.parts) < 3 or rel.parts[2] != name:
                    stray.append(str(rel))
            elif rel.parts[1:2] != ("host",):
                stray.append(str(rel))
        if stray:
            report.fail(name, "setup.py wrote outside openbot-config/skills/<slug>/ "
                              "and openbot-config/host/: " + ", ".join(stray[:3]))
        manifest = shared_config / "skills" / name / "manifest.json"
        skill_dir = shared_config / "skills" / name
        if skill_dir.is_dir() and not manifest.is_file():
            report.fail(name, "setup.py wrote skill data without manifest.json")
        elif manifest.is_file():
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except ValueError as exc:
                report.fail(name, f"manifest.json is not valid JSON: {exc}")
            else:
                if data.get("schema_version") != 1 or data.get("slug") != name:
                    report.fail(name, "manifest.json must carry schema_version 1 and this slug")
                owned = data.get("owned")
                if not isinstance(owned, list) or "config.json" not in owned:
                    report.fail(name, "manifest.json owned list must include config.json")
                for rel in owned if isinstance(owned, list) else []:
                    if str(rel).startswith("/") or ".." in pathlib.PurePosixPath(str(rel)).parts:
                        report.fail(name, f"manifest.json owned path escapes the skill folder: {rel}")
    finally:
        shutil.rmtree(run_root, ignore_errors=True)
        if base.name == ".doctor-tmp" and base.is_dir() and not any(base.iterdir()):
            base.rmdir()
    after = tree_signature(skill)
    new = sorted(set(after) - set(before))
    changed = sorted(k for k in before if k in after and before[k] != after[k])
    if new or changed:
        detail = ", ".join((new + changed)[:3])
        report.fail(name, f"setup.py wrote inside the skill folder: {detail}. "
                          "The config belongs outside it.")


def check_portable_text(report, name, rel, content, allowances):
    """Paths, commands, secrets and addresses, one file at a time."""
    hits = 0
    for lineno, line in enumerate(content.splitlines(), 1):
        found = [(token, f"{label}") for token, label in path_findings(line, allowances)]
        found += command_findings(line)
        for token, label in found:
            hits += 1
            if hits <= MAX_PER_FILE:
                report.fail(name, f"{rel}:{lineno}: '{token}' - {label}")
        for pattern, label in SECRETS:
            match = pattern.search(line)
            if match:
                report.fail(name, f"{rel}:{lineno}: possible {label}")
                break
        if pathlib.PurePosixPath(rel).name not in {"SKILL.md", "README.md"}:
            match = EMAIL.search(line)
            if match:
                report.fail(name, f"{rel}:{lineno}: email address '{match.group(0)}'")
    if hits > MAX_PER_FILE:
        report.fail(name, f"{rel}: {hits - MAX_PER_FILE} more finding(s) in this file")
    return hits


def check_skill(report, skill, readme_text, run_setup=True):
    name = skill.name
    report.checked += 1
    before = report.failures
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

    unknown = sorted(set(meta) - ALLOWED_META)
    if unknown:
        report.fail(name, "frontmatter key(s) not supported by OpenBot: "
                          + ", ".join(unknown))

    declared = meta.get("name", "")
    if not declared:
        report.fail(name, "frontmatter has no name")
    elif declared != name:
        report.fail(name, f"frontmatter name '{declared}' does not match folder")

    description = meta.get("description", "")
    if len(description) < 40:
        report.fail(name, "description is missing or shorter than 40 characters")
    elif len(description) > MAX_DESCRIPTION:
        report.fail(name, f"description is longer than {MAX_DESCRIPTION} characters")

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

    directive_scripts = ("directives.py", "directives_gate.py", "apply_directives.py")
    if any((skill / "scripts" / script).is_file() for script in directive_scripts):
        if not (skill / "references" / "directives-schema.md").is_file():
            report.fail(name, "directives script without references/directives-schema.md")

    allowances = host_allowances(report, skill)
    for path in text_files(skill):
        rel = str(path.relative_to(skill))
        content = path.read_text(encoding="utf-8", errors="replace")
        check_portable_text(report, name, rel, content, allowances)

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
    check_config_location(report, skill)
    check_temp_usage(report, skill)
    if run_setup:
        check_setup_side_effects(report, skill)

    if readme_text and f"skills/{name}/SKILL.md" not in readme_text:
        report.fail(name, "no catalog row in README.md")

    if report.failures == before:
        report.ok(name)


def read_fixtures(name):
    """One `expect  v|x  <text>` case per line, taken as opaque text."""
    path = FIXTURES / name
    if not path.is_file():
        return None
    cases = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = FIXTURE.match(line)
        if not match:
            cases.append((lineno, "?", line, "not an `expect  v|x  <text>` line"))
            continue
        expect, text = match.groups()
        body = text.split("  slug ", 1)[0]
        cases.append((lineno, expect, body, ""))
    return cases


def check_fixtures(report):
    """Both directions: a v line may not be flagged, an x line must be.

    A gate with only failing samples rots: the samples pass, and the rule quietly
    stops matching the machine in front of it.
    """
    suites = [("paths.fixtures", path_findings), ("commands.fixtures", command_findings)]
    for filename, check in suites:
        cases = read_fixtures(filename)
        if cases is None:
            report.fail("tests", f"{filename} is missing: the gate has no cases to prove "
                                 "itself against")
            continue
        for lineno, expect, text, broken in cases:
            report.fixtures += 1
            if broken:
                report.fail("tests", f"{filename}:{lineno}: {broken}")
                continue
            found = check(text)
            if expect == "v" and found:
                report.fail("tests", f"{filename}:{lineno}: must pass but was flagged "
                                     f"'{found[0][0]}'")
            elif expect == "x" and not found:
                report.fail("tests", f"{filename}:{lineno}: must fail but passed: {text}")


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

    check_fixtures(report)

    folders = sorted(p for p in SKILLS.iterdir() if p.is_dir() and not p.name.startswith("."))
    if not folders:
        print("FAIL  skills/: no skill folders")
        return 1
    for skill in folders:
        check_skill(report, skill, readme_text, run_setup)

    if not quiet or report.failures:
        print()
    if report.failures:
        print(f"{report.failures} failure(s) across {report.checked} skill(s), "
              f"{report.fixtures} fixture case(s)")
        return 1
    print(f"clean: {report.checked} skill(s), {report.fixtures} fixture case(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
