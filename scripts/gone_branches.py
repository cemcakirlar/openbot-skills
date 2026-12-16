#!/usr/bin/env python3
"""List local branches whose upstream is no longer a remote head.

A squash merge deletes the remote branch and leaves the local one. Remembering
to delete it is a chat sentence. This script is the check: it prints one line
per leftover and exits 3. It does not delete anything. A branch with no
upstream is local work and is left alone.

    python3 scripts/gone_branches.py [repo]
    python3 scripts/gone_branches.py --selftest

Exit codes: 0 none, 1 git failed or bad usage, 2 the path is not a checkout,
3 one or more local branches have an upstream that the remote no longer has.
"""

import subprocess
import sys


def remote_heads_from_ls(text, remote):
    """Turn `git ls-remote --heads` output into `remote/branch` names."""
    found = set()
    prefix = "refs/heads/"
    for line in text.splitlines():
        if "\t" not in line:
            continue
        ref = line.split("\t", 1)[1].strip()
        if ref.startswith(prefix):
            found.add(f"{remote}/{ref[len(prefix):]}")
    return found


def select_gone(branches, remote_heads):
    """Local names whose upstream is set and is not a current remote head.

    branches is a sequence of (name, upstream). upstream is `origin/topic`
    or an empty string when the branch has no upstream.
    """
    gone = []
    for name, upstream in branches:
        upstream = (upstream or "").strip()
        if not upstream:
            continue
        if upstream not in remote_heads:
            gone.append((name, upstream))
    return gone


def parse_for_each_ref(text):
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        name, _, upstream = line.partition("\t")
        rows.append((name.strip(), upstream.strip()))
    return rows


def _git(repo, args):
    try:
        result = subprocess.run(
            ["git", "-C", repo, *args],
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        return 1, "", str(exc)
    return result.returncode, result.stdout, result.stderr.strip()


def scan(repo):
    code, out, err = _git(repo, ["rev-parse", "--is-inside-work-tree"])
    if code != 0 or out.strip() != "true":
        return 2, f"not a git checkout: {repo}"
    code, listing, err = _git(
        repo,
        ["for-each-ref", "--format=%(refname:short)\t%(upstream:short)", "refs/heads"],
    )
    if code != 0:
        return 1, err or "git for-each-ref failed"
    branches = parse_for_each_ref(listing)
    remotes = sorted({upstream.split("/", 1)[0]
                      for _, upstream in branches if upstream and "/" in upstream})
    heads = set()
    for remote in remotes:
        code, listing, err = _git(repo, ["ls-remote", "--heads", remote])
        if code != 0:
            return 1, err or f"git ls-remote --heads {remote} failed"
        heads.update(remote_heads_from_ls(listing, remote))
    gone = select_gone(branches, heads)
    if not gone:
        return 0, "ok: no local branch has a missing upstream"
    lines = [f"gone: {name} upstream {upstream}" for name, upstream in gone]
    return 3, "\n".join(lines)


def selftest():
    heads = remote_heads_from_ls(
        "abc\trefs/heads/main\ndef\trefs/heads/gece-turu-01\n", "origin")
    cases = []

    def expect(label, condition, detail=""):
        cases.append((label, bool(condition), detail if not condition else ""))

    expect("ls-remote heads become remote/branch names",
           heads == {"origin/main", "origin/gece-turu-01"}, str(heads))
    branches = parse_for_each_ref(
        "main\torigin/main\n"
        "gece-turu-01\torigin/gece-turu-01\n"
        "vera/merged\torigin/vera/merged\n"
        "wip\t\n")
    gone = select_gone(branches, heads)
    expect("an open branch and main stay",
           all(name not in {item[0] for item in gone}
               for name in ("main", "gece-turu-01", "wip")), str(gone))
    expect("a branch whose upstream is gone is the only finding",
           gone == [("vera/merged", "origin/vera/merged")], str(gone))
    expect("a branch with no upstream is local work",
           "wip" not in {item[0] for item in gone}, str(gone))
    failed = [item for item in cases if not item[1]]
    for label, ok, detail in cases:
        print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": {detail}"))
    if failed:
        print(f"selftest: {len(failed)} of {len(cases)} case(s) failed")
        return 1
    print(f"selftest: {len(cases)} case(s) ok")
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ["--selftest"]:
        return selftest()
    if len(argv) > 1 or (argv and argv[0].startswith("-")):
        print("usage: python3 scripts/gone_branches.py [repo]", file=sys.stderr)
        return 1
    repo = argv[0] if argv else "."
    code, text = scan(repo)
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
