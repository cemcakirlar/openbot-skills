"""Refuse an agent-scoped clone outside the agent's own developer/<repo>.

The check is carried inside host-manager so `hm apply` needs no sibling skill.
It returns an empty string when the target is the agent's own checkout (or a
path inside it), else one `refused:` line naming the allowed clone path.
"""

import pathlib


def _within(path, base):
    try:
        pathlib.Path(path).resolve().relative_to(pathlib.Path(base).resolve())
        return True
    except ValueError:
        return False


def _reason(target, workspace, repo):
    if _within(target, workspace / "developer"):
        return f"outside the {repo} checkout"
    parent = workspace.parent
    if target == parent or _within(target, parent):
        try:
            first = target.relative_to(parent).parts[0]
        except ValueError:
            first = ""
        if first and first != workspace.name:
            return "another agent's folder"
    if "Shared" in target.parts:
        return "a shared copy"
    return "outside this agent's workspace"


def check(workspace, target, repo=None):
    workspace = pathlib.Path(workspace).expanduser().resolve()
    target = pathlib.Path(target).expanduser().resolve()
    repo = repo or target.name
    allowed = (workspace / "developer" / repo).resolve()
    if _within(target, allowed):
        return ""
    return (f"refused: {target} is {_reason(target, workspace, repo)}; "
            f"allowed clone path: {allowed}")
