"""Shared reading and checking for the fleet, so the scripts agree by construction.

Nothing here writes a file. `apply_directives.py`, `refresh_directives.py`,
`notes.py` and `audit.py` all ask this module the same questions, so a file that
one script calls current cannot be stale for another.
"""

import hashlib
import pathlib
import re

NOTES_NAME = "_my_agent_notes.md"
AGENTS_NAME = "AGENTS.md"
MIN_SHARED_CHARS = 20
MAX_BULLETS = 10
DEFAULT_SECTIONS = ["Working habits", "Lessons", "Open threads", "Local facts"]

ROLE_LINE = re.compile(r"^#\s+Role Specifics\s*:\s*(.+?)\s*$")
NOTES_TITLE = re.compile(r"^#\s+Agent Notes:\s*(.+?)\s*$")


def agent_dirs(root, prefix="agent-"):
    """Every agent workspace under a root, in a stable order.

    A workspace is a folder whose name starts with the host's prefix, so a
    sibling folder that merely holds an `AGENTS.md` is not counted as an agent.
    """
    return sorted(p for p in pathlib.Path(root).iterdir()
                  if p.is_dir() and p.name.startswith(prefix))


def workspace_name(workspace):
    """The agent's name from its own files, never from the folder name."""
    agents = pathlib.Path(workspace) / AGENTS_NAME
    if agents.is_file():
        for line in agents.read_text(encoding="utf-8").splitlines():
            match = ROLE_LINE.match(line.strip())
            if match:
                return match.group(1)
    notes = pathlib.Path(workspace) / NOTES_NAME
    if notes.is_file():
        first = notes.read_text(encoding="utf-8").splitlines()
        if first:
            match = NOTES_TITLE.match(first[0].strip())
            if match:
                return match.group(1)
    return None


def block_text(cfg):
    """The owner's directives text, or (None, path) when it is not written yet."""
    path = pathlib.Path(cfg["directives_path"])
    if not path.is_file():
        return None, path
    text = path.read_text(encoding="utf-8").strip("\n")
    if not text.startswith("# "):
        return None, path
    return text, path


def marker(block):
    return block.splitlines()[0].strip()


def split_agents_md(text, marker_text, role_text):
    """Split AGENTS.md into head, block body and role section.

    Returns None when either boundary is missing or appears twice, because a
    guess there rewrites the wrong part of the file.
    """
    if text.count(marker_text) != 1 or text.count(role_text) != 1:
        return None
    head = text.split(marker_text, 1)[0]
    body = marker_text + text.split(marker_text, 1)[1].split(role_text, 1)[0]
    role = role_text + text.split(role_text, 1)[1]
    return head, body.strip("\n"), role


def block_digest(agents_text, marker_text, role_text):
    """A short hash of the block only, so one fleet can be compared in a table."""
    parts = split_agents_md(agents_text, marker_text, role_text)
    if parts is None:
        return None
    return hashlib.sha256(parts[1].encode("utf-8")).hexdigest()[:8]


def sections_of(template_text):
    """The `## ` headings a notes template promises, in order."""
    return [line[3:].strip() for line in template_text.splitlines()
            if line.startswith("## ")]


def template_path(cfg):
    """The host's own template when configured, else the one shipped here."""
    custom = cfg.get("notes_template")
    if custom:
        path = pathlib.Path(custom)
        if path.is_file():
            return path
    return pathlib.Path(__file__).resolve().parent.parent / "references" / "notes-template.md"


def normalise(line):
    return " ".join(line.split()).lower()


def text_key(text):
    """A bullet's words only, so `- x` and `x` compare equal."""
    body = text.strip()
    if body.startswith("- "):
        body = body[2:]
    return normalise(body)


def bullet_lines(text):
    return [line.strip() for line in text.splitlines() if line.strip().startswith("- ")]


def agents_bullets(agents_text):
    """Every bullet a note must not repeat, normalised."""
    return {normalise(line) for line in bullet_lines(agents_text)
            if len(normalise(line)) >= MIN_SHARED_CHARS}


def notes_problems(notes_text, name, agents_text, sections):
    """Every shape problem in one notes file, in the order they matter."""
    problems = []
    lines = notes_text.splitlines()

    if not lines:
        return ["file is empty"]
    if lines[0] != f"# Agent Notes: {name}":
        problems.append(f"title should read '# Agent Notes: {name}'")

    heads = [line[3:].strip() for line in lines if line.startswith("## ")]
    if heads != sections:
        problems.append(f"sections are {heads}, expected {sections}")

    current, counts = None, {}
    for line in lines:
        if line.startswith("## "):
            current = line[3:].strip()
            counts[current] = 0
        elif current and line.startswith("- "):
            counts[current] += 1
    for section, count in counts.items():
        if count > MAX_BULLETS:
            problems.append(f"{section} has {count} bullets, limit is {MAX_BULLETS}")

    others = [line for line in lines[1:] if line.startswith("# ")]
    if others:
        problems.append(f"extra top-level heading: {others[0]}")

    started = False
    for line in lines[1:]:
        if line.startswith("## "):
            started = True
        elif not started and line.strip():
            problems.append(f"line before the first section: {line.strip()[:60]}")
            break

    seen = {}
    for line in bullet_lines(notes_text):
        key = normalise(line)
        seen[key] = seen.get(key, 0) + 1
    for key, count in seen.items():
        if count > 1:
            problems.append(f"line appears {count} times: {key[:60]}")

    shared = agents_bullets(agents_text)
    for key in seen:
        if len(key) >= MIN_SHARED_CHARS and key in shared:
            problems.append(f"line repeated from AGENTS.md: {key[:60]}")

    return problems


def note_owners(root, sections, prefix="agent-"):
    """Which agent wrote each note line, so a shared line is named, not guessed."""
    owners = {}
    for workspace in agent_dirs(root, prefix):
        notes = workspace / NOTES_NAME
        if not notes.is_file():
            continue
        name = workspace_name(workspace) or workspace.name
        for line in bullet_lines(notes.read_text(encoding="utf-8")):
            key = normalise(line)
            if len(key) >= MIN_SHARED_CHARS:
                owners.setdefault(key, []).append(name)
    return owners
