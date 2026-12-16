#!/usr/bin/env python3
"""Per-run scratch folder under the shared OpenBot config tree.

    python3 scripts/scratch.py new [--shared-root PATH]
    python3 scripts/scratch.py clean PATH [--shared-root PATH]
    python3 scripts/scratch.py --selftest

`new` creates <Shared>/openbot-config/skills/cloudflare-worker-site-releases/temp/<run>/
and prints its absolute path. `clean` removes one folder only when it lies
inside this skill's own temp root. Scratch never lives in an operating-system
temp folder, a user cache folder or inside the skill folder.

Exit codes: 0 done, 1 error, bad usage or a refused path, 2 shared root missing
or ambiguous (answer with --shared-root <Shared path> or OPENBOT_SKILLS_HOME).
"""

import argparse
import os
import pathlib
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone

SLUG = "cloudflare-worker-site-releases"
CONFIG_HOME_NAME = "openbot-config"


class ScratchError(Exception):
    pass


class RootMissing(ScratchError):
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


def _candidates(shared_root=None):
    out = []
    if shared_root:
        out.append(pathlib.Path(shared_root).expanduser() / CONFIG_HOME_NAME)
        return out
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


def config_home(shared_root=None):
    override = os.environ.get("OPENBOT_SKILLS_HOME")
    if override and not shared_root:
        return pathlib.Path(override).expanduser()
    candidates = _candidates(shared_root)
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise RootMissing(
            "no OpenBot root found with Agents and Shared folders; "
            "pass --shared-root <Shared path>")
    listing = ", ".join(str(path) for path in candidates)
    raise RootMissing(
        f"more than one OpenBot Shared folder found ({listing}); "
        "pass --shared-root <Shared path>")


def temp_root(shared_root=None):
    return config_home(shared_root) / "skills" / SLUG / "temp"


def new_run(shared_root=None):
    root = temp_root(shared_root)
    root.mkdir(parents=True, exist_ok=True)
    for _ in range(10):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        target = root / f"{stamp}-{uuid.uuid4().hex[:8]}"
        try:
            target.mkdir()
            return target.resolve()
        except FileExistsError:
            continue
    raise ScratchError("could not create a unique run folder")


def clean_run(raw, shared_root=None):
    root = temp_root(shared_root).resolve()
    target = pathlib.Path(raw).expanduser().resolve()
    if target == root or root not in target.parents:
        raise ScratchError(
            f"refused: {target} is outside this skill's temp root {root}")
    if not target.exists():
        return target, False
    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink()
    return target, True


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def selftest():
    try:
        base = config_home()
    except RootMissing as exc:
        print(f"selftest needs a shared root: {exc}")
        return 2
    work = base / "skills" / SLUG / "temp" / f"selftest-{uuid.uuid4().hex[:8]}"
    fake_home = work / "openbot-config"
    results = []

    def check(label, condition, detail=""):
        results.append(bool(condition))
        if condition:
            print(f"ok   {label}")
        else:
            print(f"FAIL {label}: {detail}")

    def call(args, with_home=True):
        env = dict(os.environ)
        if with_home:
            env["OPENBOT_SKILLS_HOME"] = str(fake_home)
        else:
            for key in ("OPENBOT_SKILLS_HOME", "OPENBOT_SHARED_DIR", "OPENBOT_HOME"):
                env.pop(key, None)
        return subprocess.run(
            [sys.executable, str(pathlib.Path(__file__).resolve()), *args],
            env=env, capture_output=True, text=True, timeout=20)

    try:
        first = call(["new"])
        p1 = first.stdout.strip()
        here = fake_home / "skills" / SLUG / "temp"
        check("new exits 0", first.returncode == 0, first.stderr.strip())
        check("new creates a folder under this skill's temp root",
              bool(p1) and pathlib.Path(p1).is_dir()
              and pathlib.Path(p1).parent == here.resolve(), p1)
        second = call(["new"])
        p2 = second.stdout.strip()
        check("two runs get distinct folders", second.returncode == 0 and p2 and p2 != p1,
              f"{p1} {p2}")
        cleaned = call(["clean", p1])
        check("clean removes the folder",
              cleaned.returncode == 0 and not pathlib.Path(p1).exists(), cleaned.stderr.strip())
        again = call(["clean", p1])
        check("clean is at rest when the folder is already gone",
              again.returncode == 0, again.stderr.strip())
        outside = work / "outside"
        outside.mkdir(parents=True)
        refused = call(["clean", str(outside)])
        check("clean refuses a path outside the temp root",
              refused.returncode == 1 and outside.exists(), refused.stdout.strip())
        escape = call(["clean", str(pathlib.Path(p2) / ".." / ".." / ".." / ".." / "outside")])
        check("clean refuses a dot-dot escape",
              escape.returncode == 1 and outside.exists(), escape.stdout.strip())
        shared = work / "shared"
        shared.mkdir(parents=True)
        answered = call(["new", "--shared-root", str(shared)], with_home=False)
        p3 = answered.stdout.strip()
        expected = (shared / "openbot-config" / "skills" / SLUG / "temp").resolve()
        check("--shared-root answers a missing root",
              answered.returncode == 0 and bool(p3)
              and expected in pathlib.Path(p3).parents, f"{answered.returncode} {p3} {answered.stderr.strip()}")
    finally:
        shutil.rmtree(work, ignore_errors=True)

    failed = results.count(False)
    print(f"selftest: {len(results) - failed}/{len(results)} case(s) ok")
    return 1 if failed else 0


def main(argv):
    ap = Parser(prog="scratch.py")
    ap.add_argument("--selftest", action="store_true", help="run offline checks")
    sub = ap.add_subparsers(dest="command")
    for name in ("new", "clean"):
        child = sub.add_parser(name)
        child.add_argument("--shared-root", help="Shared folder that holds openbot-config")
        if name == "clean":
            child.add_argument("path", help="run folder printed by new")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.command:
        ap.print_usage(sys.stderr)
        print(f"{ap.prog}: error: choose new, clean or --selftest", file=sys.stderr)
        return 1
    try:
        if args.command == "new":
            print(new_run(args.shared_root))
            return 0
        target, removed = clean_run(args.path, args.shared_root)
        print(f"removed {target}" if removed else f"already gone: {target}")
        return 0
    except RootMissing as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except ScratchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
