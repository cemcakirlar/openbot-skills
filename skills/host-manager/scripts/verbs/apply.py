"""Apply flow: close the diff. Second run changes nothing."""

import pathlib
import subprocess
import sys

import check
import config
import directives
import report


def _mkdir(target):
    target.mkdir(parents=True, exist_ok=True)


def _clone(remote, target, dry):
    if dry:
        return f"would clone {remote} into {target}"
    done = subprocess.run(
        ["git", "clone", "--quiet", remote, str(target)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
    )
    if done.returncode != 0:
        return f"clone failed: {done.stdout.decode('utf-8', 'replace').strip()[:200]}"
    return f"cloned {remote} into {target}"


def workspace_gate(workspace, target):
    """Ask the sibling repo-workspace-gate skill before an agent-scoped clone.

    Returns an empty string when the target is the agent's own
    developer/<repo> checkout, else the one-line refusal or installation gap.
    """
    gate = pathlib.Path(__file__).resolve().parents[3] / "repo-workspace-gate" / "scripts" / "check.py"
    if not gate.is_file():
        return f"workspace gate missing at {gate}; install repo-workspace-gate next to host-manager"
    done = subprocess.run(
        [sys.executable, str(gate), "check", str(target), "--repo", pathlib.Path(target).name,
         "--workspace", str(workspace)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
    )
    output = done.stdout.decode("utf-8", "replace").strip()
    if done.returncode != 0:
        return output or f"workspace gate exited {done.returncode}"
    return ""


def _directives_only(context, dry):
    import directives

    changed = directives.apply_workspaces(context.data, context.paths, dry=dry)
    result = directives.survey(context.data, context.paths)
    print(f"host-manager apply --only directives{' (dry run)' if dry else ''}")
    if changed:
        for line in changed:
            print(f"  {line}")
    else:
        print("  nothing to change")
    print(f"\ndirectives: {result['detail']}")
    code = 0 if result["shape"] in ("in-sync", "no-workspace") else 3
    print(f"\nexit {code}")
    return code


def run(opts):
    dry = bool(opts.get("dry_run"))
    try:
        context = check.collect()
    except config.ConfigMissing as exc:
        print(f"host-manager apply\n  no config on this machine: {exc}\n"
              "  run python3 scripts/setup.py once, then apply again\n\nexit 2")
        return 2
    if opts.get("only") == "directives":
        return _directives_only(context, dry)
    changed = []

    for item in context.lines:
        if item.status not in ("missing", "drift", "behind") or item.lane != "host":
            continue
        if item.id.startswith("directives."):
            changed.extend(directives.apply_workspaces(context.data, context.paths, dry=dry))
            continue
        if item.id.startswith("path."):
            target = pathlib.Path(item.detail)
            if not dry:
                _mkdir(target)
            changed.append(f"{'would create' if dry else 'created'} {target}")
        elif item.id.startswith("repo."):
            entry = next((row for row in context.data.get("repos", []) if row.get("id") == item.id), None)
            if entry is None:
                continue
            try:
                target = pathlib.Path(config.render(entry["path"], context.paths))
            except config.MeFolderUnknown as exc:
                changed.append(f"{item.id} left alone, {exc}")
                continue
            if entry.get("scope") == "agent":
                elsewhere = [path for path in config.sibling_targets(entry, context.paths, target)
                             if (path / ".git").exists()]
                if elsewhere:
                    changed.append(f"{item.id} left alone, one clone is enough for this host")
                    continue
                workspace_folder = context.paths.get("me_folder")
                if not workspace_folder:
                    changed.append(f"{item.id} left alone, {config.unresolved.get('me_folder', 'agent workspace unknown')}")
                    continue
                workspace = pathlib.Path(context.paths["agents_root"]) / workspace_folder
                refusal = workspace_gate(workspace, target)
                if refusal:
                    changed.append(f"{item.id} left alone, {refusal}")
                    continue
            if target.is_dir():
                changed.append(f"{item.id} exists but is not a clone, left alone")
                continue
            if not dry:
                target.parent.mkdir(parents=True, exist_ok=True)
            changed.append(_clone(entry["remote"], target, dry))

    after = check.collect()
    host_left = [item for item in after.lines if item.status in report.BAD and item.lane == "host"]
    if not host_left and not dry and after.accepted_version != after.declared_version:
        after.data["state_version"] = after.declared_version
        config.save(after.data)
        after = check.collect()

    plot = "\n".join(f"  {line}" for line in changed) if changed else "  nothing to change"
    print(f"host-manager apply{' (dry run)' if dry else ''}")
    print(plot)
    print()
    print(report.render(after.lines, after.unexpected, ""))
    owner_left = [item for item in after.lines if item.status in report.BAD and item.lane == "owner"]
    if not changed:
        print("\nno change")
    if owner_left:
        print(f"{len(owner_left)} item(s) need the owner, listed under DRIFT")
    print(f"\nexit {after.exit_code}")
    return after.exit_code
