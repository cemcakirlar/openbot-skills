#!/usr/bin/env python3
"""Prove the repository workspace gate and its hook installer.

Builds a throwaway agents tree with this agent's own clone, another agent's
clone and a shared copy, then checks the pass and refuse cases, JSON output and
the hook install/status/remove cycle.

    python3 scripts/selftest.py

Exit codes: 0 every case agreed with the promise, 1 at least one did not.
"""

import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import uuid

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check  # noqa: E402
import config  # noqa: E402
import hook  # noqa: E402


def call(module, argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = module.main(argv)
    return code, out.getvalue()


def main():
    cases = []

    def expect(label, condition, detail=""):
        cases.append((label, bool(condition), detail))

    base = config.temp_root()
    tmp = base / f"selftest-{uuid.uuid4().hex[:8]}"
    tmp.mkdir(parents=True, exist_ok=True)
    os.environ["OPENBOT_SKILLS_HOME"] = str(tmp)
    agents = tmp / "OpenBot" / "Agents"
    me = agents / "agent-me"
    other = agents / "agent-other"
    own = me / "developer" / "demo-repo"
    other_clone = other / "developer" / "demo-repo"
    shared = tmp / "OpenBot" / "Shared" / "demo-repo"
    for path in (own / ".git", other_clone / ".git", shared / ".git"):
        path.mkdir(parents=True, exist_ok=True)
    (own / "sub").mkdir()
    allowed = str(own.resolve())

    code, out = call(check, ["check", str(own), "--repo", "demo-repo", "--workspace", str(me)])
    expect("own clone passes and names the allowed path",
           code == 0 and out.startswith("ok:") and allowed in out, out)

    code, out = call(check, ["check", str(own / "sub"), "--repo", "demo-repo",
                             "--workspace", str(me)])
    expect("a path inside the own clone passes", code == 0 and allowed in out, out)

    code, out = call(check, ["check", "--repo", "demo-repo", "--workspace", str(me)])
    expect("--repo resolves before the clone exists", code == 0 and allowed in out, out)

    code, out = call(check, ["check", str(shared), "--workspace", str(me)])
    expect("a shared copy fails with the reason and the allowed clone path",
           code == 3 and out.startswith("refused:") and "shared copy" in out
           and f"allowed clone path: {allowed}" in out, out)

    code, out = call(check, ["check", str(other_clone), "--repo", "demo-repo",
                             "--workspace", str(me)])
    expect("another agent's folder fails with the reason and the allowed clone path",
           code == 3 and "refused:" in out and "another agent's folder" in out
           and f"allowed clone path: {allowed}" in out, out)

    code, out = call(check, ["check", str(me / "developer" / "other-repo"),
                             "--repo", "demo-repo", "--workspace", str(me)])
    expect("a different repository in the own workspace fails",
           code == 3 and "outside the demo-repo checkout" in out and allowed in out, out)

    code, out = call(check, ["check", str(shared), "--workspace", str(me), "--json"])
    data = json.loads(out) if out.strip().startswith("{") else {}
    expect("--json returns the refusal fields",
           code == 3 and data.get("ok") is False and data.get("allowed") == allowed
           and "shared copy" in data.get("reason", ""), out)

    code, out = call(check, ["check", "--workspace", str(me)])
    expect("a missing repository name asks with exit 2", code == 2 and "ASK:" in out, out)
    code, out = call(check, ["check", str(own), "--repo", "../escape", "--workspace", str(me)])
    expect("a path-like repository name is refused as bad usage",
           code == 1 and "not a plain name" in out, out)

    code, out = call(hook, ["install", "demo-repo", "--workspace", str(me)])
    pre_commit = own / ".git" / "hooks" / "pre-commit"
    expect("hook install writes a managed pre-commit hook in the own clone",
           code == 0 and pre_commit.is_file()
           and hook.MARKER in pre_commit.read_text(encoding="utf-8")
           and "check.py" in pre_commit.read_text(encoding="utf-8"), out)
    code, out = call(hook, ["install", "demo-repo", "--workspace", str(me)])
    expect("a second hook install changes nothing",
           code == 0 and "already installed, no change" in out, out)
    code, out = call(hook, ["status", "demo-repo", "--workspace", str(me)])
    expect("hook status reports the installed hook", code == 0 and "installed:" in out, out)

    if os.name != "nt":
        done = subprocess.run([str(pre_commit)], cwd=str(own), stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, check=False)
        expect("the installed hook calls the gate and passes in the own clone",
               done.returncode == 0, done.stdout.decode("utf-8", "replace"))

    code, out = call(hook, ["remove", "demo-repo", "--workspace", str(me)])
    expect("hook remove deletes the managed hook",
           code == 0 and not pre_commit.exists(), out)
    code, out = call(hook, ["status", "demo-repo", "--workspace", str(me)])
    expect("hook status reports absence after removal", code == 3 and "absent:" in out, out)

    pre_commit.parent.mkdir(parents=True, exist_ok=True)
    pre_commit.write_text("#!/bin/sh\necho owner hook\n", encoding="utf-8")
    code, out = call(hook, ["install", "demo-repo", "--workspace", str(me)])
    expect("hook install refuses an unmanaged existing hook without --force",
           code == 1 and "pass --force" in out
           and "owner hook" in pre_commit.read_text(encoding="utf-8"), out)
    code, out = call(hook, ["install", "demo-repo", "--workspace", str(me), "--force"])
    expect("hook install --force replaces an unmanaged hook",
           code == 0 and hook.MARKER in pre_commit.read_text(encoding="utf-8"), out)

    code, out = call(hook, ["install", "missing-repo", "--workspace", str(me)])
    expect("hook install refuses when the own clone does not exist",
           code == 2 and "no own clone" in out, out)

    shutil.rmtree(tmp, ignore_errors=True)
    if base.is_dir() and not any(base.iterdir()):
        base.rmdir()
        skill_dir = base.parent
        if skill_dir.is_dir() and not any(skill_dir.iterdir()):
            skill_dir.rmdir()
    failed = [case for case in cases if not case[1]]
    for label, ok, detail in cases:
        print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": {detail}"))
    if failed:
        print(f"selftest: {len(failed)} of {len(cases)} case(s) failed")
        return 1
    print(f"selftest: {len(cases)} case(s) ok, own clone, shared copy, another agent, JSON and hook checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
