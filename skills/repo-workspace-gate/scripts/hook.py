#!/usr/bin/env python3
"""Install, inspect or remove the repo-workspace-gate pre-commit hook.

    python3 scripts/hook.py install <repo> [--workspace <path>] [--force]
    python3 scripts/hook.py status <repo> [--workspace <path>]
    python3 scripts/hook.py remove <repo> [--workspace <path>]

The hook lives only in the agent's own `<workspace>/developer/<repo>/.git/hooks`
folder. It calls `scripts/check.py check --workspace <path> --repo <repo>`
before each commit, so a clone that was moved or shared refuses commits.

Exit codes: 0 installed or absent as reported, 1 error, refused or bad usage,
2 an answer is needed (workspace, repository name or own clone not found).
"""

import argparse
import os
import pathlib
import shlex
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check  # noqa: E402

MARKER = "# repo-workspace-gate hook"
NAME = "pre-commit"


def hook_text(workspace, repo):
    script = pathlib.Path(__file__).resolve().with_name("check.py")
    return (
        "#!/bin/sh\n"
        f"{MARKER}\n"
        f"exec python3 {shlex.quote(str(script))} check "
        f"--workspace {shlex.quote(str(workspace))} --repo {shlex.quote(repo)}\n"
    )


def hook_path(workspace, repo):
    return check.allowed_path(workspace, repo) / ".git" / "hooks" / NAME


def managed(path):
    return path.is_file() and MARKER in path.read_text(encoding="utf-8", errors="replace")


def resolve(opts):
    workspace = check.find_workspace(opts.get("workspace"))
    if workspace is None:
        print("ASK: which agent workspace owns this clone? Pass --workspace <path>.")
        return None, 2
    repo = str(opts.get("repo") or "").strip()
    if not repo:
        print("error: name the repository")
        return None, 1
    if not check.REPO_NAME.match(repo):
        print(f"error: repository name {repo!r} is not a plain name")
        return None, 1
    clone = check.allowed_path(workspace, repo)
    if not (clone / ".git").exists():
        print(f"error: no own clone at {clone}; create it with git clone first")
        return None, 2
    return (workspace, repo), 0


def main(argv):
    parser = argparse.ArgumentParser(prog="hook.py")
    parser.add_argument("action", choices=("install", "status", "remove"))
    parser.add_argument("repo_positional", nargs="?")
    parser.add_argument("--repo", default="")
    parser.add_argument("--workspace", default="")
    parser.add_argument("--force", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 1
    opts = {"repo": args.repo or args.repo_positional or "",
            "workspace": args.workspace, "force": args.force}
    resolved, code = resolve(opts)
    if resolved is None:
        return code
    workspace, repo = resolved
    path = hook_path(workspace, repo)
    if args.action == "status":
        if managed(path):
            print(f"installed: {path}")
            return 0
        print(f"absent: {path}")
        return 3
    if args.action == "remove":
        if not path.exists():
            print(f"absent: {path}")
            return 0
        if not managed(path):
            print(f"refused: {path} exists and was not installed by repo-workspace-gate")
            return 1
        path.unlink()
        print(f"removed: {path}")
        return 0

    wanted = hook_text(workspace, repo)
    if path.exists():
        current = path.read_text(encoding="utf-8", errors="replace")
        if current == wanted:
            print(f"already installed, no change: {path}")
            return 0
        if not managed(path) and not args.force:
            print(f"refused: {path} exists and was not installed by repo-workspace-gate; "
                  "pass --force to replace it")
            return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(wanted, encoding="utf-8")
    if os.name != "nt":
        os.chmod(path, 0o755)
    print(f"installed: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
