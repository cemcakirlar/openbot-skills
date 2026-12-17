"""Commit identity built from the running agent, the host slug and config.

An agent on a shared machine cannot trust a global git identity: the account
belongs to the owner. Commands build the agent's own signature from three
facts instead: the profile name of the running agent, the host slug, and the
owner's email form in `agent_email_pattern` (with `{agent}` and `{host}`
filled from the two slugs). The result is passed directly to git with
`-c user.name=... -c user.email=...`, so no per-user identity file, include or
global git setting is needed.
"""

import json
import os
import pathlib
import re
import sqlite3

import config
import probe

IDENTITY_TOKENS = config.IDENTITY_TOKENS
EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PLACEHOLDER = re.compile(r"\{([^{}]*)\}")
HOST_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,30}$")


class IdentityError(Exception):
    """The commit identity cannot be resolved; code follows the shared exits."""

    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


def slugify(name):
    """The lowercase ASCII form used in agent commit emails and folder slugs."""
    table = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    value = str(name).translate(table).lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "agent"


def pattern_problem(pattern):
    """Return one line saying why an email form is unusable, else empty."""
    if not isinstance(pattern, str) or not pattern.strip():
        return "agent_email_pattern is not set in config"
    text = pattern.strip()
    if any(char.isspace() for char in text):
        return "agent_email_pattern must not contain whitespace"
    names = PLACEHOLDER.findall(text)
    unknown = sorted({name for name in names if name not in IDENTITY_TOKENS})
    if unknown:
        return ("agent_email_pattern uses unknown placeholder(s): "
                + ", ".join("{" + name + "}" for name in unknown))
    rest = PLACEHOLDER.sub("", text)
    if "{" in rest or "}" in rest:
        return "agent_email_pattern has an unmatched brace"
    for token in IDENTITY_TOKENS:
        if token not in names:
            return f"agent_email_pattern must contain {{{token}}}"
    sample = text.replace("{agent}", "agent").replace("{host}", "host")
    if not EMAIL.match(sample):
        return f"agent_email_pattern {text!r} does not produce an email address"
    return ""


def current_agent_id():
    """The running agent's folder id, from the environment or this file's path."""
    given = os.environ.get("OPENBOT_AGENT_ID", "").strip()
    if given:
        return given
    for parent in pathlib.Path(__file__).resolve().parents:
        if re.fullmatch(r"agent-[0-9a-f-]{36}", parent.name):
            return parent.name
    return ""


def _profile_name(data, agent_id):
    path = pathlib.Path(probe.chat_store_path(data)).expanduser()
    if not path.is_file():
        raise IdentityError(
            f"OpenBot store not found at {path}; cannot resolve the running "
            "agent's profile name for the commit"
        )
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error as exc:
        raise IdentityError(f"cannot open {path} read-only: {exc}")
    try:
        rows = db.execute(
            "select agent_json from projection_agents where agent_id = ?",
            (agent_id,),
        ).fetchall()
    except sqlite3.Error as exc:
        raise IdentityError(f"cannot read agent {agent_id} from {path}: {exc}")
    finally:
        db.close()
    if not rows:
        raise IdentityError(
            f"OpenBot store has no profile for {agent_id}; run hm from the "
            "skill installed in your agent workspace or set OPENBOT_AGENT_ID"
        )
    name = ""
    for (raw,) in rows:
        try:
            record = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if isinstance(record, dict):
            name = str(record.get("name") or "").strip()
    if not name or "\n" in name or "\r" in name:
        raise IdentityError(f"OpenBot profile {agent_id} has no usable name")
    return name


def resolve(data, host=""):
    """Return the commit identity for the running agent on this host."""
    pattern = data.get("agent_email_pattern") or ""
    problem = pattern_problem(pattern)
    if problem:
        raise IdentityError(
            f"{problem}; set it with `python3 scripts/setup.py --set "
            "agent_email_pattern='{agent}@{host}.example.com'`",
            2,
        )
    host = str(host or data.get("host_name") or "").strip()
    if not host:
        raise IdentityError("host_name is not set in config; pass the host slug")
    if not HOST_SLUG.match(host):
        raise IdentityError(
            f"host slug {host!r} must be lowercase letters, digits and hyphens "
            "(2-31 chars)"
        )
    agent_id = current_agent_id()
    if not agent_id:
        raise IdentityError(
            "cannot tell which agent is running: run hm from the skill "
            "installed in your agent workspace or set OPENBOT_AGENT_ID"
        )
    name = _profile_name(data, agent_id)
    agent = slugify(name)
    email = pattern.strip().format(agent=agent, host=host)
    if not EMAIL.match(email):
        raise IdentityError(
            f"agent_email_pattern produces {email!r}, which is not an email address"
        )
    return {"agent": agent, "host": host, "name": name, "email": email,
            "agent_id": agent_id}


def git_args(identity):
    """Git command-line options that sign one command as this identity."""
    return ["-c", f"user.name={identity['name']}",
            "-c", f"user.email={identity['email']}"]
