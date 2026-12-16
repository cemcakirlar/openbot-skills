#!/usr/bin/env python3
"""Resolve and check one repository target against the agent's own checkout.

    python3 scripts/check.py check <path> [--repo <name>] [--workspace <path>]
    python3 scripts/check.py check --repo <name> [--workspace <path>]
    python3 scripts/check.py check --selftest

The allowed clone is always `<workspace>/developer/<repo>`, where `<workspace>`
is the agent workspace that owns this installed skill. A target equal to that
clone or inside it passes; a shared copy, another agent's folder or any other
path is refused with one line naming the allowed clone path.

Exit codes: 0 allowed, 1 error or bad usage, 2 an answer is needed (cannot find
the agent workspace or repository name), 3 refused by the gate.
"""

import json
import os
import pathlib
import re
import sys

REPO_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def find_workspace(explicit=None):
    """The agent workspace that owns this gate, or None when it cannot be found."""
    if explicit:
        return pathlib.Path(explicit).expanduser().resolve()
    env = os.environ.get("OPENBOT_AGENT_WORKSPACE")
    if env:
        return pathlib.Path(env).expanduser().resolve()
    for start in (pathlib.Path(__file__).resolve(), pathlib.Path.cwd().resolve()):
        for folder in (start, *start.parents):
            if (folder / ".agents" / "skills").is_dir() or (folder / ".claude" / "skills").is_dir():
                return folder
    return None


def repo_from_target(target):
    parts = pathlib.Path(target).parts
    for index, part in enumerate(parts[:-1]):
        if part == "developer" and index + 1 < len(parts):
            return parts[index + 1]
    return pathlib.Path(target).name


def allowed_path(workspace, repo):
    return pathlib.Path(workspace).resolve() / "developer" / repo


def is_within(path, base):
    try:
        pathlib.Path(path).resolve().relative_to(pathlib.Path(base).resolve())
        return True
    except ValueError:
        return False


def refusal_reason(target, allowed, workspace, repo):
    target = pathlib.Path(target).resolve()
    allowed = pathlib.Path(allowed).resolve()
    workspace = pathlib.Path(workspace).resolve()
    own_developer = workspace / "developer"
    if is_within(target, own_developer):
        return f"outside the {repo} checkout"
    parent = workspace.parent
    if target == parent or is_within(target, parent):
        try:
            first = target.relative_to(parent).parts[0]
        except ValueError:
            first = ""
        if first and first != workspace.name:
            return "another agent's folder"
    if "Shared" in target.parts:
        return "a shared copy"
    return "outside this agent's workspace"


def evaluate(target, repo, workspace):
    workspace = pathlib.Path(workspace).resolve()
    allowed = allowed_path(workspace, repo)
    resolved = pathlib.Path(target).expanduser().resolve()
    if is_within(resolved, allowed):
        return {
            "ok": True,
            "repo": repo,
            "workspace": str(workspace),
            "target": str(resolved),
            "allowed": str(allowed),
            "reason": "",
        }
    reason = refusal_reason(resolved, allowed, workspace, repo)
    return {
        "ok": False,
        "repo": repo,
        "workspace": str(workspace),
        "target": str(resolved),
        "allowed": str(allowed),
        "reason": reason,
    }


def render(result):
    if result["ok"]:
        return f"ok: {result['target']} is this agent's checkout ({result['allowed']})"
    return (f"refused: {result['target']} is {result['reason']}; "
            f"allowed clone path: {result['allowed']}")


def selftest():
    import selftest as selftest_module
    return selftest_module.main()


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    args = list(argv)
    if args and args[0] == "check":
        args = args[1:]
    if "--selftest" in args:
        return selftest()
    workspace_arg = ""
    json_out = False
    repo = ""
    target = ""
    index = 0
    while index < len(args):
        item = args[index]
        if item in ("--workspace", "--repo"):
            if index + 1 >= len(args):
                print(f"error: {item} needs a value")
                return 1
            if item == "--workspace":
                workspace_arg = args[index + 1]
            else:
                repo = args[index + 1]
            index += 2
            continue
        if item == "--json":
            json_out = True
            index += 1
            continue
        if item.startswith("-"):
            print(f"error: unknown option {item}")
            return 1
        if target:
            print(f"error: unexpected argument {item}")
            return 1
        target = item
        index += 1

    workspace = find_workspace(workspace_arg)
    if workspace is None:
        print("ASK: which agent workspace owns this checkout? Pass --workspace <path> "
              "or set OPENBOT_AGENT_WORKSPACE.")
        return 2
    if not repo and target:
        repo = repo_from_target(target)
    if not repo:
        print("ASK: name the repository with --repo <name> or pass a target path.")
        return 2
    if not REPO_NAME.match(repo):
        print(f"error: repository name {repo!r} is not a plain name")
        return 1
    if not target:
        target = str(allowed_path(workspace, repo))
    result = evaluate(target, repo, workspace)
    if json_out:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(render(result))
    return 0 if result["ok"] else 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
