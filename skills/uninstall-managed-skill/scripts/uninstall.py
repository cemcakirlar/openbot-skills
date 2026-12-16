#!/usr/bin/env python3
"""List, inspect and remove managed skill data under the shared config tree.

Every skill that has a setup step owns one folder:
<Shared>/openbot-config/skills/<slug>/ with config.json, state/, temp/ and
manifest.json written by setup. Host-wide files live under
<Shared>/openbot-config/host/ and are never touched here.

    python3 scripts/uninstall.py list
    python3 scripts/uninstall.py inspect <slug>
    python3 scripts/uninstall.py uninstall <slug>          # dry run
    python3 scripts/uninstall.py uninstall <slug> --yes    # delete that folder
    python3 scripts/uninstall.py --shared-root <Shared path> list
    python3 scripts/uninstall.py --json list

Exit 0 success including dry run, 1 error/bad usage/unknown slug, 2 shared
config root missing or ambiguous.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import shutil
import sys

CONFIG_HOME_NAME = "openbot-config"
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class RootMissing(Exception):
    pass


def _openbot_root(start):
    try:
        current = pathlib.Path(start).resolve()
    except OSError:
        return None
    for folder in (current, *current.parents):
        if (folder / "Agents").is_dir() and (folder / "Shared").is_dir():
            return folder
    return None


def _config_candidates():
    out = []
    shared = os.environ.get("OPENBOT_SHARED_DIR")
    if shared:
        out.append(pathlib.Path(shared).expanduser() / CONFIG_HOME_NAME)
    openbot_home = os.environ.get("OPENBOT_HOME")
    if openbot_home:
        out.append(pathlib.Path(openbot_home).expanduser() / "Shared" / CONFIG_HOME_NAME)
    for start in (pathlib.Path.cwd(), pathlib.Path(__file__).resolve().parent):
        root = _openbot_root(start)
        if root:
            out.append(root / "Shared" / CONFIG_HOME_NAME)
    home = pathlib.Path.home()
    fallback = home / "OpenBot" / "Shared" / CONFIG_HOME_NAME
    if fallback.exists() or ((home / "OpenBot" / "Agents").is_dir()
                             and (home / "OpenBot" / "Shared").is_dir()):
        out.append(fallback)
    unique = []
    seen = set()
    for path in out:
        key = str(path.resolve())
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def config_home():
    override = os.environ.get("OPENBOT_SKILLS_HOME")
    if override:
        return pathlib.Path(override).expanduser()
    candidates = _config_candidates()
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise RootMissing(
            "no OpenBot root found with Agents and Shared folders; "
            "pass --shared-root <Shared path>"
        )
    listing = ", ".join(str(path) for path in candidates)
    raise RootMissing(
        f"more than one OpenBot Shared folder found ({listing}); "
        "pass --shared-root <Shared path>"
    )


def agents_root(root):
    """Where agent workspaces live: beside Shared, or given explicitly."""
    override = os.environ.get("OPENBOT_AGENTS_ROOT")
    if override:
        return pathlib.Path(override).expanduser()
    beside = root.parent.parent / "Agents"
    if beside.is_dir():
        return beside
    fallback = pathlib.Path.home() / "OpenBot" / "Agents"
    if fallback.is_dir():
        return fallback
    return None


def installed_skills(agents, root):
    """slug -> sorted agent folder names that have it installed."""
    owners = {}
    if not agents or not agents.is_dir():
        return owners
    for agent in sorted(agents.glob("agent-*")):
        seen = set()
        for harness in (".agents", ".claude"):
            skill_dir = agent / harness / "skills"
            if not skill_dir.is_dir():
                continue
            for entry in skill_dir.iterdir():
                if (entry / "SKILL.md").is_file():
                    seen.add(entry.name)
        for slug in seen:
            owners.setdefault(slug, []).append(agent.name)
    return owners


def has_example(slug, owners, agents):
    if not agents:
        return False
    for agent in owners.get(slug, []):
        candidate = agents / agent / ".agents" / "skills" / slug / "config.example.json"
        if candidate.is_file():
            return True
    return False


def read_manifest(slug, folder):
    """Return (manifest, error). A missing manifest is reported as missing."""
    path = folder / "manifest.json"
    if not path.is_file():
        return None, "manifest.json missing"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"manifest.json unreadable: {exc}"
    if not isinstance(data, dict):
        return None, "manifest.json must hold a JSON object"
    if data.get("schema_version") != 1:
        return None, "manifest.json schema_version must be 1"
    if data.get("slug") != slug:
        return None, "manifest.json slug does not match its folder"
    owned = data.get("owned")
    if not isinstance(owned, list) or not owned:
        return None, "manifest.json owned must be a non-empty list"
    for item in owned:
        if not isinstance(item, str) or not item:
            return None, "manifest.json owned entries must be relative paths"
        pure = pathlib.PurePosixPath(item)
        if pure.is_absolute() or ".." in pure.parts:
            return None, f"manifest.json owned path escapes the skill folder: {item}"
    shared_refs = data.get("shared_refs", [])
    if not isinstance(shared_refs, list) or not all(isinstance(x, str) for x in shared_refs):
        return None, "manifest.json shared_refs must be a list of paths"
    patterns = data.get("routine_patterns", [slug])
    if not isinstance(patterns, list) or not all(isinstance(x, str) for x in patterns):
        return None, "manifest.json routine_patterns must be a list of strings"
    return data, None


def walk_tree(folder):
    """Collect files, directories and symlinks without following any link."""
    files, dirs, links = [], [], []

    def visit(current):
        entries = sorted(os.scandir(current), key=lambda entry: entry.name)
        for entry in entries:
            path = pathlib.Path(entry.path)
            rel = path.relative_to(folder).as_posix()
            if entry.is_symlink():
                links.append(rel)
            elif entry.is_dir(follow_symlinks=False):
                dirs.append(rel)
                visit(path)
            elif entry.is_file(follow_symlinks=False):
                info = entry.stat(follow_symlinks=False)
                files.append({"path": rel, "bytes": info.st_size, "mtime": info.st_mtime})

    visit(folder)
    return files, dirs, links


def routine_candidates(slug, patterns, agents):
    """Workspace launchers or scripts whose name or text references the skill."""
    hits = []
    if not agents or not agents.is_dir():
        return hits
    needles = [p for p in patterns if p] or [slug]
    if slug not in needles:
        needles.append(slug)
    for agent in sorted(agents.glob("agent-*")):
        scripts = agent / "scripts"
        if not scripts.is_dir():
            continue
        for path in sorted(scripts.iterdir()):
            if not path.is_file():
                continue
            haystack = path.name
            try:
                haystack += "\n" + path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                pass
            if any(needle in haystack for needle in needles):
                hits.append(f"{agent.name}/scripts/{path.name}")
    return hits


def describe(slug, skills_root, owners, agents):
    folder = skills_root / slug
    manifest, error = read_manifest(slug, folder)
    files, dirs, links = walk_tree(folder)
    installed = slug in owners
    if error and error != "manifest.json missing":
        status = "invalid-manifest"
    elif not installed:
        status = "orphan"
    elif manifest is not None:
        status = "registered"
    else:
        status = "unregistered"
    patterns = (manifest or {}).get("routine_patterns", [slug])
    return {
        "slug": slug,
        "path": str(folder),
        "status": status,
        "installed_agents": owners.get(slug, []),
        "installed": installed,
        "manifest": manifest,
        "manifest_error": error,
        "shared_refs": (manifest or {}).get("shared_refs", []),
        "files": files,
        "directories": dirs,
        "symlinks": links,
        "file_count": len(files),
        "total_bytes": sum(item["bytes"] for item in files),
        "updated_at": max((item["mtime"] for item in files), default=folder.stat().st_mtime),
        "routine_candidates": routine_candidates(slug, patterns, agents),
    }


def managed_dirs(skills_root):
    if not skills_root.is_dir():
        return []
    out = []
    for entry in sorted(skills_root.iterdir(), key=lambda p: p.name):
        if entry.name.startswith("."):
            continue
        if entry.is_dir() and not entry.is_symlink() and SLUG_RE.match(entry.name):
            out.append(entry.name)
    return out


def installed_without_data(skills_root, owners, agents):
    present = set(managed_dirs(skills_root))
    missing = []
    for slug in sorted(owners):
        if slug in present:
            continue
        if has_example(slug, owners, agents):
            missing.append(slug)
    return missing


def emit_json(payload):
    print(json.dumps(payload, indent=2))


def cmd_list(args, root):
    skills_root = root / "skills"
    agents = args.agents
    owners = installed_skills(agents, root)
    entries = [describe(slug, skills_root, owners, agents) for slug in managed_dirs(skills_root)]
    missing = installed_without_data(skills_root, owners, agents)
    if args.json:
        emit_json({"shared_root": str(root), "skills": entries,
                   "installed_without_data": missing})
        return 0
    print(f"Managed skill data under {skills_root}")
    if not entries:
        print("no managed skill folders found")
    else:
        header = f"{'slug':<30} {'status':<17} {'agents':>6} {'files':>6} {'bytes':>9}"
        print(header)
        for entry in entries:
            print(f"{entry['slug']:<30} {entry['status']:<17} "
                  f"{len(entry['installed_agents']):>6} {entry['file_count']:>6} "
                  f"{entry['total_bytes']:>9}")
    print("")
    orphans = [entry["slug"] for entry in entries if entry["status"] == "orphan"]
    print("orphans: " + (", ".join(orphans) if orphans else "none"))
    print("installed setup-capable skills without data: "
          + (", ".join(missing) if missing else "none"))
    return 0


def cmd_inspect(args, root):
    slug = args.slug
    if not SLUG_RE.match(slug):
        print(f"error: not a valid skill slug: {slug!r}")
        return 1
    skills_root = root / "skills"
    folder = skills_root / slug
    if not folder.is_dir() or folder.is_symlink():
        print(f"error: no managed folder for {slug} at {folder}")
        return 1
    agents = args.agents
    owners = installed_skills(agents, root)
    entry = describe(slug, skills_root, owners, agents)
    if args.json:
        emit_json(entry)
        return 0
    print(f"{entry['slug']}  [{entry['status']}]")
    print(f"folder: {entry['path']}")
    print(f"installed agents: {', '.join(entry['installed_agents']) or 'none'}")
    print(f"files: {entry['file_count']} ({entry['total_bytes']} bytes)")
    print(f"manifest: {'ok' if entry['manifest'] else entry['manifest_error']}")
    if entry["shared_refs"]:
        print(f"shared refs (never deleted): {', '.join(entry['shared_refs'])}")
    print("routine candidates: " + (", ".join(entry["routine_candidates"]) or "none"))
    return 0


def cmd_uninstall(args, root):
    slug = args.slug
    if not SLUG_RE.match(slug):
        print(f"error: not a valid skill slug: {slug!r}")
        return 1
    skills_root = root / "skills"
    folder = skills_root / slug
    if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
        print(f"error: refusing to remove a symlink or non-folder at {folder}")
        return 1
    if not folder.is_dir():
        print(f"error: nothing to remove for {slug} at {folder}")
        return 1
    agents = args.agents
    owners = installed_skills(agents, root)
    entry = describe(slug, skills_root, owners, agents)
    if entry["manifest_error"] and entry["manifest_error"] != "manifest.json missing":
        print(f"error: {entry['manifest_error']}; refusing to delete {folder}")
        return 1
    if entry["symlinks"]:
        print("error: folder contains symlinks, refusing to delete: "
              + ", ".join(entry["symlinks"]))
        return 1
    payload = {"slug": slug, "path": str(folder), "status": entry["status"],
               "file_count": entry["file_count"], "total_bytes": entry["total_bytes"],
               "files": [item["path"] for item in entry["files"]],
               "shared_refs": entry["shared_refs"],
               "routine_candidates": entry["routine_candidates"], "removed": False}
    if not args.yes:
        if args.json:
            emit_json(payload)
        else:
            print(f"dry run: would remove {folder} "
                  f"({entry['file_count']} files, {entry['total_bytes']} bytes)")
            for item in entry["files"]:
                print(f"  {item['path']}")
            if entry["shared_refs"]:
                print("kept (shared host data): " + ", ".join(entry["shared_refs"]))
            if entry["routine_candidates"]:
                print("routine candidates (delete via OpenBot routine tools): "
                      + ", ".join(entry["routine_candidates"]))
            print("run again with --yes to delete")
        return 0
    shutil.rmtree(folder)
    payload["removed"] = True
    if args.json:
        emit_json(payload)
    else:
        print(f"removed {folder} ({entry['file_count']} files, {entry['total_bytes']} bytes)")
        if entry["shared_refs"]:
            print("kept (shared host data): " + ", ".join(entry["shared_refs"]))
        if entry["routine_candidates"]:
            print("remove related routines via OpenBot routine tools; candidates: "
                  + ", ".join(entry["routine_candidates"]))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="Manage skill data under openbot-config.")
    parser.add_argument("--shared-root", help="the host's Shared folder, holding openbot-config")
    parser.add_argument("--agents-root", help="folder holding agent workspaces")
    parser.add_argument("--json", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    list_p = sub.add_parser("list", help="list managed skill folders and their status")
    list_p.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    inspect_p = sub.add_parser("inspect", help="show one managed skill folder")
    inspect_p.add_argument("slug")
    inspect_p.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    uninstall_p = sub.add_parser("uninstall", help="dry run by default; --yes deletes")
    uninstall_p.add_argument("slug")
    uninstall_p.add_argument("--yes", action="store_true")
    uninstall_p.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    return parser


def main(argv):
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "shared_root", None) and args.command:
        shared = pathlib.Path(args.shared_root).expanduser()
        os.environ["OPENBOT_SKILLS_HOME"] = str(shared / CONFIG_HOME_NAME)
        os.environ.pop("OPENBOT_SHARED_DIR", None)
    elif getattr(args, "shared_root", None):
        os.environ["OPENBOT_SHARED_DIR"] = os.path.expanduser(args.shared_root)
    try:
        root = config_home()
    except RootMissing as exc:
        ask = (f"ASK: where is this host's Shared folder? ({exc}). "
               "Pass --shared-root <Shared path>.")
        if getattr(args, "json", False):
            emit_json({"status": "shared_root_needed", "ask": ask[5:]})
        else:
            print(ask)
        return 2
    agents = agents_root(root)
    if getattr(args, "agents_root", None):
        agents = pathlib.Path(args.agents_root).expanduser()
    args.agents = agents
    if args.command == "list":
        return cmd_list(args, root)
    if args.command == "inspect":
        return cmd_inspect(args, root)
    return cmd_uninstall(args, root)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.exit(main(sys.argv[1:]))
