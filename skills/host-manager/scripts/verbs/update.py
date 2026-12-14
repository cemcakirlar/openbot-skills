"""Update flow: refresh what is declared. Only the clones are touched."""

import pathlib
import subprocess

import config


def _git(target, *args):
    """Return (exit code, output). A failure is reported, never printed raw."""
    try:
        done = subprocess.run(
            ["git", "-C", str(target), *args],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False, timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return 127, ""
    return done.returncode, done.stdout.decode("utf-8", "replace").strip()


def run(opts):
    try:
        data = config.load()
    except config.ConfigMissing as exc:
        print(f"update: no config at {exc}; run: python3 scripts/setup.py once")
        return 2
    paths = config.resolve_paths(data)
    repos = [entry for entry in data.get("repos", []) if entry.get("id")]
    if not repos:
        print("update: no repositories declared on this host")
        return 0
    failed = []
    for entry in repos:
        try:
            target = pathlib.Path(config.render(entry["path"], paths))
        except config.MeFolderUnknown as exc:
            print(f"{entry['id']}  skipped, {exc}")
            failed.append(entry["id"])
            continue
        if not (target / ".git").exists():
            if entry.get("scope") == "agent":
                elsewhere = [path for path in config.sibling_targets(entry, paths, target)
                             if (path / ".git").exists()]
                if elsewhere:
                    print(f"{entry['id']}  no clone in this agent workspace, nothing to fetch here")
                    continue
            print(f"{entry['id']}  skipped, no clone at {target}")
            failed.append(entry["id"])
            continue
        code, clone_url = _git(target, "remote", "get-url", "origin")
        if not clone_url:
            print(f"{entry['id']}  skipped, the clone has no origin remote")
            failed.append(entry["id"])
            continue
        if entry.get("remote") and clone_url != entry["remote"]:
            print(f"{entry['id']}  config says {entry['remote']} but the clone uses {clone_url}")
            failed.append(entry["id"])
            continue
        code, output = _git(target, "fetch", "--prune", "--quiet")
        if code != 0:
            first = output.splitlines()[0] if output else f"git exited {code}"
            print(f"{entry['id']}  fetch failed: {first}")
            failed.append(entry["id"])
            continue
        code, upstream = _git(target, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
        if code != 0 or not upstream:
            print(f"{entry['id']}  fetched, no upstream branch configured")
            continue
        if _git(target, "rev-parse", "--verify", "HEAD")[0] != 0:
            print(f"{entry['id']}  fetched, no local commit yet, upstream is {upstream}")
            continue
        _, behind = _git(target, "rev-list", "--count", f"HEAD..{upstream}")
        _, ahead = _git(target, "rev-list", "--count", f"{upstream}..HEAD")
        print(f"{entry['id']}  fetched, {behind or '0'} behind and {ahead or '0'} ahead of {upstream}")
    return 1 if failed else 0
