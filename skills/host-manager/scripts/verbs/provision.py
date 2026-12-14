"""Provision flow: build a machine from its tracked host declaration.

A host is declared once, in a repository, as `hosts/<name>/host.json`. This verb
turns that file into a machine: the declared paths are created, the declared
repos are cloned, and a pointer is written so every later run reads the repo
instead of a local copy. Running it twice changes nothing.

It never overwrites something that already exists, and it never touches a path
that the declaration does not name.
"""

import json
import os
import pathlib
import subprocess

import config


def _repo_dir(opts):
    """The local clone of the hosts repo, cloning it when only a remote is given."""
    given = opts.get("repo") or os.environ.get("OPENBOT_HOSTS")
    if not given:
        recorded = config.pointer()
        if recorded:
            given = recorded["repo"]
        else:
            raise config.ConfigMissing(
                "no host repo: pass --repo <path or remote>, or set OPENBOT_HOSTS"
            )
    target = pathlib.Path(config.expand(given))
    if (target / "hosts").is_dir():
        return target, None
    looks_remote = "://" in str(given) or str(given).startswith("git@")
    if not looks_remote:
        raise config.ConfigMissing(f"{target} holds no hosts/ folder")
    into = pathlib.Path(config.expand(opts.get("into") or "~/openbot-hosts"))
    if (into / "hosts").is_dir():
        return into, f"cloned earlier into {into}"
    if opts.get("dry_run"):
        return into, f"would clone {given} into {into}"
    into.parent.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(["git", "clone", "--quiet", str(given), str(into)],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    if done.returncode != 0:
        text = done.stdout.decode("utf-8", "replace").strip()[:200]
        raise config.ConfigMissing(f"clone of {given} failed: {text}")
    return into, f"cloned {given} into {into}"


def _declare(repo_dir, name):
    path = repo_dir / "hosts" / name / "host.json"
    if not path.is_file():
        available = sorted(child.name for child in (repo_dir / "hosts").iterdir()
                           if child.is_dir() and not child.name.startswith("_"))
        listed = ", ".join(available) or "none"
        raise config.ConfigMissing(f"{path} does not exist. declared hosts: {listed}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise config.ConfigMissing(f"{path} is not valid JSON: {exc}")
    config.validate_host(data, path)
    return path, data


def _clone(remote, target, dry):
    if target.is_dir():
        return f"left {target} alone, it already exists"
    if dry:
        return f"would clone {remote} into {target}"
    target.parent.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(["git", "clone", "--quiet", remote, str(target)],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    if done.returncode != 0:
        text = done.stdout.decode("utf-8", "replace").strip()[:200]
        return f"clone of {remote} failed: {text}"
    return f"cloned {remote} into {target}"


def run(opts):
    dry = bool(opts.get("dry_run"))
    lines = []
    failed = []

    try:
        repo_dir, note = _repo_dir(opts)
    except config.ConfigMissing as exc:
        print(f"provision: {exc}")
        return 1
    if note:
        lines.append(note)

    name = opts.get("host") or config.hostname()
    try:
        path, data = _declare(repo_dir, name)
    except config.ConfigMissing as exc:
        print(f"provision: {exc}")
        return 1
    lines.append(f"host {name} from {path}")

    paths = dict(data["paths"])
    paths["agents_root"] = config.expand(paths["agents_root"])
    paths["shared_root"] = config.expand(paths["shared_root"])

    for key in ("agents_root", "shared_root"):
        target = pathlib.Path(paths[key])
        if target.is_dir():
            lines.append(f"kept {target}")
            continue
        if dry:
            lines.append(f"would create {target}")
            continue
        try:
            target.mkdir(parents=True, exist_ok=True)
            lines.append(f"created {target}")
        except OSError as exc:
            lines.append(f"could not create {target}: {exc}")
            failed.append(key)

    for entry in data["repos"]:
        if entry.get("scope") == "agent" and "{me_folder}" in str(entry["path"]):
            lines.append(f"{entry['id']} left for hm apply, an agent-scoped repo needs "
                         "an agent workspace and this run has none")
            continue
        try:
            target = pathlib.Path(config.render(entry["path"], paths))
        except config.ConfigMissing as exc:
            lines.append(f"{entry['id']} skipped: {exc}")
            failed.append(entry["id"])
            continue
        message = _clone(entry["remote"], target, dry)
        lines.append(f"{entry['id']} {message}")
        if "failed" in message:
            failed.append(entry["id"])

    if failed:
        lines.append(f"pointer not written, {len(failed)} step(s) failed")
    elif dry:
        lines.append(f"would write {config.pointer_path()}")
    else:
        try:
            written = config.save_pointer(repo_dir, name)
            lines.append(f"wrote {written}")
        except OSError as exc:
            lines.append(f"could not write the pointer: {exc}")
            failed.append("pointer")

    print("provision" + (" (dry run)" if dry else ""))
    for line in lines:
        print(f"  {line}")
    if failed:
        print(f"failed: {', '.join(failed)}")
        return 1
    return 0
