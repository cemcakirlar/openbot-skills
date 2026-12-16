"""Sync this host's agent workspaces into a hosts repository clone.

One direction, one folder: `hosts/<host>/agents/<slug>/...` is written from the
live server, and nothing outside that folder is read or written. The profile
comes from the OpenBot store read-only; the rules, notes, lock file, avatar and
workspace scripts come from the server's own files. `sync` commits its folder
and pushes only with `--push`; `check` compares without writing and exits 3 on
drift. Exit 0 ok, 1 error or refused, 2 setup required, 3 drift from check.
"""

import hashlib
import json
import os
import pathlib
import re
import sqlite3
import subprocess

import config
import probe

AGENT_FIELDS = (
    "id",
    "name",
    "title",
    "description",
    "provider",
    "model",
    "reasoningEffort",
    "access",
    "computerUse",
    "notifications",
    "avatarSeed",
    "avatarHue",
    "marketplaceSource",
)

SECRET_CONTENT = (
    "gh" + r"s_[A-Za-z0-9]{20,}",
    "gh" + r"p_[A-Za-z0-9]{20,}",
    "github" + r"_pat_",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"AKIA[0-9A-Z]{16}",
    r"xox[baprs]-[A-Za-z0-9-]{10,}",
)
SECRET_NAME = (".env", ".pem", ".key", "id_rsa", "credential")
AVATAR_URL = re.compile(r"^openbot-avatar://agent/(?P<agent>[^/?]+)\?v=(?P<version>[^&]+)")
TEXT_SUFFIXES = (".md", ".json", ".py", ".sh", ".yaml", ".yml", ".txt")
MANIFEST = ".sync-manifest.json"
GIT_IDENTITY_DIR = pathlib.Path.home() / ".gitconfig.d"


class AgentsError(Exception):
    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


def _slugify(name):
    table = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    value = str(name).translate(table).lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "agent"


def _stable_json(payload):
    return (json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def _read_agents(con):
    rows = con.execute("select agent_id, agent_json from projection_agents").fetchall()
    agents = {}
    for agent_id, raw in rows:
        data = json.loads(raw)
        record = {k: data[k] for k in AGENT_FIELDS if k in data}
        record.setdefault("id", agent_id)
        avatar = data.get("avatarUrl")
        if isinstance(avatar, str) and avatar.startswith("openbot-avatar://"):
            record["avatarUrl"] = avatar
        agents[agent_id] = record
    return agents


def _workdirs(agents_root, prefix):
    root = pathlib.Path(agents_root)
    if not root.is_dir():
        raise AgentsError(f"agents root {root} is missing")
    return sorted(p for p in root.iterdir()
                  if p.is_dir() and p.name.startswith(prefix) and (p / "AGENTS.md").is_file())


def _read_avatar(agent_id, url):
    match = AVATAR_URL.match(url or "")
    if not match or match["agent"] != agent_id:
        print(f"warn: unreadable avatar URL for {agent_id}, skipped")
        return None
    folder = probe.openbot_dir() / "avatars" / "agents" / agent_id
    if not folder.is_dir():
        print(f"warn: avatar folder for {agent_id} is missing, skipped")
        return None
    version = match["version"]
    matches = sorted(p for p in folder.iterdir() if p.is_file() and p.stem == version)
    if not matches:
        print(f"warn: avatar file {version} for {agent_id} is missing, skipped")
        return None
    source = matches[0]
    suffix = source.suffix.lower()
    if suffix not in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
        print(f"warn: avatar for {agent_id} has an unexpected type {suffix!r}, skipped")
        return None
    return f"avatar{suffix}", source.read_bytes()


def _collect(data, paths):
    db_path = probe.chat_store_path(data)
    if not pathlib.Path(db_path).is_file():
        raise AgentsError(f"no OpenBot store at {db_path}; run setup once and retry")
    try:
        db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error as exc:
        raise AgentsError(f"cannot open {db_path} read-only: {exc}")
    try:
        agents = _read_agents(db)
    except sqlite3.Error as exc:
        raise AgentsError(f"cannot read agents from {db_path}: {exc}")
    finally:
        db.close()

    prefix = data.get("agent_prefix") or "agent-"
    workdirs = _workdirs(paths["agents_root"], prefix)
    if not workdirs:
        raise AgentsError(f"no agent workspaces under {paths['agents_root']}, refusing to change the hosts folder")

    desired = {}
    seen = {}
    for workspace in workdirs:
        record = agents.get(workspace.name)
        if not record:
            print(f"warn: database has no profile for {workspace.name}, skipped")
            continue
        slug = _slugify(record.get("name") or workspace.name)
        if slug in seen:
            slug = f"{slug}-{workspace.name[-6:]}"
            print(f"warn: agent slug collision with {seen[slug.rsplit('-', 1)[0]]}, using {slug}")
        seen[slug] = workspace.name
        prefix_path = f"{slug}/"
        desired[f"{prefix_path}AGENTS.md"] = (workspace / "AGENTS.md").read_bytes()
        notes = workspace / "_my_agent_notes.md"
        if notes.is_file():
            desired[f"{prefix_path}_my_agent_notes.md"] = notes.read_bytes()
        desired[f"{prefix_path}setup.json"] = _stable_json(record)
        if isinstance(record.get("avatarUrl"), str):
            avatar = _read_avatar(workspace.name, record["avatarUrl"])
            if avatar:
                name, blob = avatar
                desired[f"{prefix_path}{name}"] = blob
        lock = workspace / ".openbot" / "skills-lock.json"
        if lock.is_file():
            try:
                desired[f"{prefix_path}skills-lock.json"] = _stable_json(
                    json.loads(lock.read_text(encoding="utf-8")))
            except ValueError as exc:
                raise AgentsError(f"{lock} is not valid JSON: {exc}")
        scripts = workspace / "scripts"
        if scripts.is_dir():
            for path in sorted(p for p in scripts.rglob("*") if p.is_file()):
                if "__pycache__" in path.parts or path.suffix == ".pyc":
                    continue
                relative = path.relative_to(scripts).as_posix()
                desired[f"{prefix_path}scripts/{relative}"] = path.read_bytes()

    manifest = {
        "version": 1,
        "tool": "host-manager-agents",
        "files": {path: hashlib.sha256(blob).hexdigest()
                  for path, blob in sorted(desired.items())},
    }
    desired[MANIFEST] = _stable_json(manifest)
    return desired


def _guard(desired):
    for path, blob in desired.items():
        if any(token in path.lower() for token in SECRET_NAME):
            raise AgentsError(f"refusing to sync {path}: looks like credential material")
        if not path.endswith(TEXT_SUFFIXES):
            continue
        text = blob.decode("utf-8", "replace")
        for pattern in SECRET_CONTENT:
            if re.search(pattern, text):
                raise AgentsError(f"refusing to sync {path}: secret pattern {pattern!r} found")


def _target(data, paths, opts):
    host = str(data.get("host_name") or "").strip()
    if not host:
        raise AgentsError("no host name configured; run bin/hm register --name <name> first")
    raw = str(opts.get("repo") or data.get("hosts_repo") or "").strip()
    try:
        repo = pathlib.Path(config.render(raw, paths)) if raw else pathlib.Path(paths["shared_root"]) / "openbot-hosts"
    except (config.MeFolderUnknown, config.ConfigMissing) as exc:
        raise AgentsError(str(exc))
    repo = pathlib.Path(config.expand(repo))
    if not (repo / ".git").is_dir():
        raise AgentsError(f"no hosts repository clone at {repo}; run bin/hm register first or pass --repo")
    host_file = repo / "hosts" / host / "host.json"
    if not host_file.is_file():
        raise AgentsError(f"hosts/{host}/host.json is missing from {repo}; run bin/hm register first")
    relative = pathlib.Path("hosts") / host / "agents"
    return host, repo, relative


def _existing(repo, relative):
    root = repo / relative
    if not root.is_dir():
        return {}
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file()}


def drift(data, opts=None):
    """Return (host, repo, relative, desired, writes, deletes) without writing."""
    opts = opts or {}
    paths = config.resolve_paths(data)
    host, repo, relative = _target(data, paths, opts)
    desired = _collect(data, paths)
    _guard(desired)
    existing = _existing(repo, relative)
    writes = sorted(path for path, blob in desired.items() if existing.get(path) != blob)
    deletes = sorted(path for path in existing if path not in desired)
    return host, repo, relative, desired, writes, deletes


def _git(repo, *args):
    try:
        done = subprocess.run(["git", "-C", str(repo), *args],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              check=False, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, str(exc)
    return done.returncode, done.stdout.decode("utf-8", "replace").strip()


def _identity_args():
    """Read this agent's git identity when the hosts clone sits outside a workspace."""
    agent_id = os.environ.get("OPENBOT_AGENT_ID", "").strip()
    if not agent_id:
        for parent in pathlib.Path(__file__).resolve().parents:
            if re.fullmatch(r"agent-[0-9a-f-]{36}", parent.name):
                agent_id = parent.name
                break
    if not agent_id:
        return []
    path = GIT_IDENTITY_DIR / f"{agent_id}.gitconfig"
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    name = re.search(r"^\s*name\s*=\s*(.+)$", text, re.MULTILINE)
    email = re.search(r"^\s*email\s*=\s*(.+)$", text, re.MULTILINE)
    if name and email:
        return ["-c", f"user.name={name.group(1).strip()}",
                "-c", f"user.email={email.group(1).strip()}"]
    return []


def _push(repo):
    code, output = _git(repo, "push", "--quiet", "origin", "HEAD")
    if code == 0:
        return "origin", ""
    first = output
    code, output = _git(repo, "pull", "--rebase", "--quiet")
    if code != 0:
        return "", f"push rejected and the rebase failed: {output[:200] or first[:200]}"
    code, output = _git(repo, "push", "--quiet", "origin", "HEAD")
    if code == 0:
        return "origin, after one rebase", ""
    return "", f"push failed: {output[:200]}"


def _apply(repo, relative, desired, writes, deletes):
    root = repo / relative
    for path in deletes:
        target = root / path
        if target.exists():
            target.unlink()
    for path in writes:
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(desired[path])
    if root.is_dir():
        for folder in sorted(root.rglob("*"), reverse=True):
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()


def run(opts):
    sub = str(opts.get("sub") or "").strip()
    if sub not in ("sync", "check"):
        print("host-manager agents\n  usage: bin/hm agents sync|check [--push] [--dry-run] [--repo PATH]\n\nexit 1")
        return 1
    try:
        data = config.load()
    except config.ConfigMissing as exc:
        print(f"host-manager agents {sub}\n  no config on this machine: {exc}\n"
              "  run python3 scripts/setup.py once, then try again\n\nexit 2")
        return 2
    title = f"host-manager agents {sub}"
    try:
        host, repo, relative, desired, writes, deletes = drift(data, opts)
    except AgentsError as exc:
        print(f"{title}\n  {exc}\n\nexit {exc.code}")
        return exc.code

    def line(key, value):
        return f"  {key:<11}{value}"

    target_label = relative.as_posix()
    if sub == "check":
        print(title)
        print(line("repo", repo))
        print(line("file", f"{target_label}/"))
        print(line("host", host))
        print(line("files", len(desired)))
        if not writes and not deletes:
            print("\nin sync: nothing to write or remove")
            print("\nexit 0")
            return 0
        print(f"\ndrift: {len(writes)} to write, {len(deletes)} to remove")
        for path in writes[:20]:
            print(f"  + {target_label}/{path}")
        if len(writes) > 20:
            print(f"  + ... and {len(writes) - 20} more")
        for path in deletes[:20]:
            print(f"  - {target_label}/{path}")
        if len(deletes) > 20:
            print(f"  - ... and {len(deletes) - 20} more")
        print("\nexit 3")
        return 3

    dry = bool(opts.get("dry_run"))
    push = bool(opts.get("push"))
    print(title)
    print(line("repo", repo))
    print(line("file", f"{target_label}/"))
    print(line("host", host))
    print(line("files", len(desired)))
    if not writes and not deletes:
        print("\nin sync: nothing to write or remove")
        print("\nexit 0")
        return 0

    print(f"  drift      {len(writes)} to write, {len(deletes)} to remove")
    for path in writes[:20]:
        print(f"    + {path}")
    if len(writes) > 20:
        print(f"    + ... and {len(writes) - 20} more")
    for path in deletes[:20]:
        print(f"    - {path}")
    if len(deletes) > 20:
        print(f"    - ... and {len(deletes) - 20} more")
    if dry:
        print("\ndry run: nothing written")
        print("\nexit 0")
        return 0

    _apply(repo, relative, desired, writes, deletes)
    code, output = _git(repo, "add", "-A", "--", target_label)
    if code != 0:
        print(f"{title}\ngit add failed: {output[:200]}\n\nexit 1")
        return 1
    code, staged = _git(repo, "diff", "--cached", "--name-only", "--", target_label)
    if code != 0:
        print(f"{title}\ngit diff failed: {staged[:200]}\n\nexit 1")
        return 1
    if not staged:
        print("\nin sync: nothing staged")
        print("\nexit 0")
        return 0
    changed = len(staged.splitlines())
    message = opts.get("message") or f"hosts: sync {host} agents"
    identity = _identity_args()
    code, output = _git(repo, *identity, "commit", "--quiet", "-m", message, "--", target_label)
    if code != 0:
        print(f"{title}\ngit commit failed: {output[:240]}\n\nexit 1")
        return 1
    print(line("written", f"{relative.as_posix()}/  ({changed} file{'' if changed == 1 else 's'})"))
    print(line("committed", message))

    pushed, problem = ("", "")
    if push:
        pushed, problem = _push(repo)
        print(line("pushed", pushed or "no"))
    else:
        print(line("pushed", "no, the commit stays local; --push sends it"))
    if problem:
        print(f"\n{problem}\nthe agents folder is committed here, the remote does not have it yet")
        print("\nexit 1")
        return 1
    print("\nexit 0")
    return 0
