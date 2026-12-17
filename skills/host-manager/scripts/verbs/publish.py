"""Publish one hosts commit as a single pull request.

`register`, `prepare`, `docker render` and `agents sync` commit on the clone
first, then call `offer` when `--push` is set. The commit moves onto
`<host>/<topic>` and `main` is never pushed. A missing or failing
`scripts/doctor.py` in that clone pushes nothing and leaves the new files out
of the worktree, so the next run still sees the drift. One open request for
the branch is updated; a second is not opened. Nothing here merges.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import uuid

import config
import identity

TOPICS = ("agents", "register", "prepare", "docker")


def _git(repo, *args):
    try:
        done = subprocess.run(["git", "-C", str(repo), *args],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              check=False, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, str(exc)
    return done.returncode, done.stdout.decode("utf-8", "replace").strip()


def _gh(repo, *args):
    env = os.environ.copy()
    env["GH_PROMPT_DISABLED"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        done = subprocess.run(["gh", *args], cwd=str(repo), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              check=False, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, str(exc)
    return done.returncode, done.stdout.decode("utf-8", "replace").strip()


def _rev(repo, ref):
    code, output = _git(repo, "rev-parse", "--verify", ref)
    if code != 0:
        return ""
    return output.splitlines()[-1].strip()


def _branch_name(host, topic):
    return f"{host}/{topic}"


def _status_paths(repo):
    code, output = _git(repo, "status", "--porcelain", "--untracked-files=all")
    if code != 0:
        return code, [], output
    paths = []
    for line in output.splitlines():
        if len(line) < 4:
            continue
        path = line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        paths.append(path.strip())
    return 0, paths, ""


def _matches_published(repo, host, path):
    """True when this worktree file already matches a topic branch for the host."""
    prefix = f"hosts/{host}/"
    if not path.startswith(prefix):
        return False
    full = pathlib.Path(repo) / path
    if not full.is_file():
        return False
    code, hashed = _git(repo, "hash-object", "--", path)
    if code != 0:
        return False
    blob = hashed.strip()
    for topic in TOPICS:
        ref = f"refs/heads/{_branch_name(host, topic)}"
        if not _rev(repo, ref):
            continue
        code, have = _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}:{path}")
        if code == 0 and have.strip() == blob:
            return True
    return False


def _unsafe_paths(repo, host):
    code, paths, output = _status_paths(repo)
    if code != 0:
        return None, f"could not read the clone status: {output[:200]}"
    unsafe = [path for path in paths if not _matches_published(repo, host, path)]
    return unsafe, ""


def _scratch():
    root = pathlib.Path(config.temp_root()) / "publish"
    root.mkdir(parents=True, exist_ok=True)
    parent = root / uuid.uuid4().hex
    parent.mkdir()
    return parent


def _doctor(repo, branch):
    parent = _scratch()
    tree = parent / "tree"
    try:
        code, output = _git(repo, "worktree", "add", "--detach", "--quiet", str(tree), branch)
        if code != 0:
            return f"could not check the hosts doctor: {output[:200]}"
        if not (tree / "scripts" / "doctor.py").is_file():
            return "hosts repository has no scripts/doctor.py; no pull request opened"
        try:
            done = subprocess.run([sys.executable, "scripts/doctor.py"], cwd=str(tree),
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  check=False, timeout=120)
        except (OSError, subprocess.SubprocessError) as exc:
            return f"hosts doctor could not run; no pull request opened: {exc}"
        if done.returncode != 0:
            text = done.stdout.decode("utf-8", "replace").strip()
            last = text.splitlines()[-1] if text else "doctor failed"
            return f"hosts doctor failed; no pull request opened: {last[:200]}"
        return ""
    finally:
        _git(repo, "worktree", "remove", "--force", str(tree))
        shutil.rmtree(parent, ignore_errors=True)


def _changed_paths(repo, host, branch):
    ref = f"refs/heads/{branch}"
    code, names = _git(repo, "diff", "--name-only", f"origin/main...{ref}")
    if code != 0:
        return []
    prefix = f"hosts/{host}/"
    return [path for path in names.splitlines() if path.startswith(prefix)]


def _restore(repo, host, topics):
    """Put published host files back in the worktree without moving main."""
    for topic in topics:
        branch = _branch_name(host, topic)
        paths = _changed_paths(repo, host, branch)
        if not paths:
            continue
        _git(repo, "checkout", f"refs/heads/{branch}", "--", *paths)
    _git(repo, "reset", "--mixed", "--quiet", "HEAD")


def _checkout_base(repo, base):
    if base not in ("main", "master"):
        if _rev(repo, "refs/heads/main"):
            base = "main"
        elif _rev(repo, "refs/heads/master"):
            base = "master"
        else:
            return 0, ""
    code, output = _git(repo, "checkout", "--quiet", base)
    if code != 0:
        code, output = _git(repo, "checkout", "--force", "--quiet", base)
    return code, output


def _abandon(repo, host, topic, base):
    """Leave the unpublished commit off the worktree so the next run retries."""
    _git(repo, "rebase", "--abort")
    _checkout_base(repo, base)
    others = [name for name in TOPICS if name != topic]
    _restore(repo, host, others)


def _rejected(output):
    text = output.lower()
    return "rejected" in text or "non-fast-forward" in text or "fetch first" in text


def _push_branch(repo, branch, identity_args):
    if branch in ("main", "master") or branch.startswith("refs/"):
        return "refusing to push main"
    refspec = f"refs/heads/{branch}:refs/heads/{branch}"
    code, output = _git(repo, "push", "--quiet", "origin", refspec)
    if code == 0:
        return ""
    if not _rejected(output):
        return f"push failed: {output[:200]}"
    code, fetched = _git(repo, "fetch", "--quiet", "origin", "main")
    if code != 0:
        return f"push rejected and the fetch failed: {fetched[:200] or output[:200]}"
    _git(repo, "fetch", "--quiet", "origin",
         f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
    before = _rev(repo, f"refs/heads/{branch}")
    code, reb = _git(repo, *identity_args, "rebase", "--onto", "origin/main",
                     "origin/main", branch)
    if code != 0:
        _git(repo, "rebase", "--abort")
        return f"push rejected and the rebase failed: {reb[:200] or output[:200]}"
    after = _rev(repo, f"refs/heads/{branch}")
    if after != before:
        problem = _doctor(repo, branch)
        if problem:
            return problem
    code, output = _git(repo, "push", "--quiet", "--force-with-lease", "origin", refspec)
    if code != 0:
        return f"push failed: {output[:200]}"
    return ""


def _body(host, topic, message, author_name):
    slug = identity.slugify(author_name)
    text = message.strip() or f"hosts: {topic} {host}"
    return (f"from:{slug}@{host}\n\n{text}\n\n"
            f"Published by host-manager on `{host}/{topic}`. "
            f"This updates `hosts/{host}/` for `{topic}`. "
            "The main branch is not pushed. Merging stays with the repository owner.\n")


def _url_from(output):
    urls = [line.strip() for line in output.splitlines() if line.strip().startswith("http")]
    return urls[-1] if urls else ""


def _pull_request(repo, branch, message, host, topic, author_name):
    code, output = _gh(repo, "pr", "list", "--head", branch, "--base", "main",
                       "--state", "open", "--json", "number,url")
    if code != 0:
        return "", f"could not list pull requests: {output[:200]}"
    try:
        rows = json.loads(output or "[]")
    except ValueError:
        return "", f"could not read pull requests: {output[:200]}"
    if not isinstance(rows, list):
        return "", "could not read pull requests"
    body = _body(host, topic, message, author_name)
    title = (message.strip() or f"hosts: {topic} {host}").splitlines()[0][:120]
    if rows:
        number = rows[0].get("number")
        url = str(rows[0].get("url") or "")
        code, output = _gh(repo, "pr", "edit", str(number), "--body", body)
        if code != 0:
            return "", f"could not update the pull request: {output[:200]}"
        return url, ""
    code, output = _gh(repo, "pr", "create", "--base", "main", "--head", branch,
                       "--title", title, "--body", body)
    if code != 0:
        return "", f"could not open the pull request: {output[:200]}"
    url = _url_from(output)
    if not url:
        return "", f"the pull request opened but no URL was printed: {output[:200]}"
    return url, ""


def offer(repo, host, topic, message, author_name, identity_args=()):
    """Publish HEAD. Return (branch, url, problem). A problem means nothing was merged.

    The worktree is left matching the published files only after the request
    exists. Any earlier failure puts main back and withholds this topic's
    files, so a drift check runs the publish again.
    """
    repo = pathlib.Path(repo)
    host = str(host or "").strip()
    topic = str(topic or "").strip()
    author_name = str(author_name or "").strip()
    if topic not in TOPICS:
        return "", "", f"unknown publish topic {topic!r}"
    if not identity.HOST_SLUG.match(host):
        return "", "", (f"host slug {host!r} must be lowercase letters, digits and hyphens "
                        "(2-31 chars)")
    if not author_name or "\n" in author_name or "\r" in author_name:
        return "", "", "the running agent has no usable name, so no pull request was opened"
    branch = _branch_name(host, topic)
    head = _rev(repo, "HEAD")
    parent = _rev(repo, "HEAD^")
    if not head or not parent:
        return "", "", "the commit to publish has no parent; it stays local"
    code, current = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    if code != 0:
        return "", "", f"could not read the current branch: {current[:200]}"
    current = current.strip()
    on_base = current in ("main", "master", "HEAD")
    if not on_base and current != branch:
        return "", "", (f"refusing to publish from branch {current}; "
                        f"expected main or {branch}")

    if on_base:
        unsafe, problem = _unsafe_paths(repo, host)
        if problem:
            return "", "", problem
        if unsafe:
            shown = ", ".join(unsafe[:5])
            return "", "", (f"the clone has other uncommitted changes ({shown}); "
                            "the commit stays local and was not published")
        code, output = _git(repo, "branch", "-f", branch, head)
        if code != 0:
            return "", "", f"could not move the commit onto {branch}: {output[:200]}"
        code, output = _git(repo, "reset", "--hard", "--quiet", parent)
        if code != 0:
            return "", "", f"could not return the clone to the parent commit: {output[:200]}"
        base = "main" if current == "HEAD" else current
    else:
        base = "main" if _rev(repo, "refs/heads/main") else current

    code, output = _git(repo, "fetch", "--quiet", "origin", "main")
    if code != 0:
        if on_base:
            _abandon(repo, host, topic, base)
        return "", "", f"could not fetch origin main: {output[:200]}"
    if not _rev(repo, "origin/main"):
        if on_base:
            _abandon(repo, host, topic, base)
        return "", "", "origin/main is missing after fetch; nothing was published"

    code, output = _git(repo, *identity_args, "rebase", "--onto", "origin/main", parent, branch)
    if code != 0:
        _abandon(repo, host, topic, base)
        return "", "", f"could not rebase {branch} onto origin/main: {output[:200]}"

    problem = _doctor(repo, branch)
    if problem:
        _abandon(repo, host, topic, base)
        return "", "", problem

    problem = _push_branch(repo, branch, identity_args)
    if problem:
        _abandon(repo, host, topic, base)
        return "", "", problem

    url, problem = _pull_request(repo, branch, message, host, topic, author_name)
    if problem:
        _abandon(repo, host, topic, base)
        return "", "", problem

    code, output = _checkout_base(repo, base if on_base else "main")
    if code != 0:
        return branch, url, f"the request is open but the clone could not return to main: {output[:200]}"
    _restore(repo, host, [name for name in TOPICS if name != topic] + [topic])
    return branch, url, ""
