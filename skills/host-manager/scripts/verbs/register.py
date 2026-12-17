"""Register flow: write this host into a hosts repository clone.

One direction, one file. The machine exports what it declares into
`hosts/<name>/host.json`; no other host file is read and nothing is scanned, so a
host that never registers stays invisible to this command. It never writes into
the skill folder and never keeps a second copy of the answer.

Exit 0 registered or already current, 1 refused, failed or bad usage, 2 setup
required (missing or incomplete config; run `python3 scripts/setup.py` once).
"""

import json
import pathlib
import re
import socket
import subprocess

import config
import identity
import schema

SCHEMA_VERSION = 2
REPO_FIELDS = ("id", "path", "remote", "scope")
ACCOUNT_FIELDS = ("id", "match", "lane")
PARK_FIELDS = ("id", "reason")
CONTAINER = re.compile(r"^[0-9a-f]{12}$")


def _run(command, timeout):
    try:
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              check=False, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, str(exc)
    return done.returncode, done.stdout.decode("utf-8", "replace").strip()


def _git(repo, *args):
    return _run(["git", "-C", str(repo), *args], 120)


def _short(value):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return text if len(text) <= 120 else text[:117] + "..."


def _name(opts, data):
    given = str(opts.get("name") or data.get("host_name") or "").strip()
    if given:
        return given, ""
    host = socket.gethostname().split(".", 1)[0].strip().lower()
    if CONTAINER.match(host):
        return "", (f"this machine is named {host!r}, a container id rather than a host name.\n"
                    "pass one: bin/hm register --name <name>")
    return host, ""


def _repository(opts, data, paths):
    """The clone to write into, opening it from a remote only when told."""
    given = str(opts.get("repo") or "").strip()
    configured = str(data.get("hosts_repo") or "").strip()
    if given:
        target = pathlib.Path(config.expand(given))
    elif configured:
        try:
            target = pathlib.Path(config.render(configured, paths))
        except (config.MeFolderUnknown, config.ConfigMissing) as exc:
            return None, "", str(exc)
    else:
        target = pathlib.Path(paths["shared_root"]) / "openbot-hosts"
    remote = str(opts.get("remote") or data.get("hosts_remote") or "").strip()
    if (target / ".git").is_dir():
        return target, "", ""
    if target.exists():
        return None, "", f"{target} exists but is not a git clone"
    if not remote:
        return None, "", (f"no hosts repository at {target}\n"
                          "clone it there, or pass --remote <url> and this command opens it")
    if opts.get("dry_run"):
        return None, f"{remote} (not cloned, this is a dry run)", ""
    code, output = _run(["git", "clone", "--quiet", remote, str(target)], 300)
    if code != 0:
        return None, "", f"clone failed: {output[:300]}"
    return target, remote, ""


def _payload(name, data, os_code, runtime):
    """The host file this machine's config describes. Config keys only."""
    return {
        "schema": SCHEMA_VERSION,
        "host": name,
        "os": os_code,
        "runtime": runtime,
        "paths": {key: str(data["paths"].get(key, "")) for key in ("agents_root", "shared_root")},
        "repos": [{key: row[key] for key in REPO_FIELDS if key in row}
                  for row in data.get("repos", []) if isinstance(row, dict)],
        "accounts": [{key: row[key] for key in ACCOUNT_FIELDS if key in row}
                     for row in data.get("accounts", []) if isinstance(row, dict)],
        "checks_disabled": [{key: row[key] for key in PARK_FIELDS if key in row}
                            for row in data.get("checks_disabled", []) if isinstance(row, dict)],
        "state_version": int(data.get("state_version", 0)),
    }


def _difference(old, new):
    return [f"  {key}: {_short(old.get(key))} -> {_short(new[key])}"
            for key in new if old.get(key) != new[key]]


def _line(key, value):
    return f"  {key:<11}{value}"


def _counts(payload):
    return (f"repos {len(payload['repos'])}, accounts {len(payload['accounts'])}, "
            f"parked {len(payload['checks_disabled'])}, state_version {payload['state_version']}")


def _remember(data, name, repo, remote):
    """Bootstrap keys: where this host registers itself. Never in a host file."""
    values = dict(data)
    changed = False
    for key, value in (("host_name", name), ("hosts_repo", str(repo)), ("hosts_remote", remote)):
        if value and values.get(key) != value:
            values[key] = value
            changed = True
    if not changed:
        return None
    return config.save(values)


def _push(repo, identity_args=()):
    """One push, one rebase retry. A failure is returned, never hidden."""
    code, output = _git(repo, "push", "--quiet", "origin", "HEAD")
    if code == 0:
        return "origin", ""
    first = output
    code, output = _git(repo, *identity_args, "pull", "--rebase", "--quiet")
    if code != 0:
        return "", f"push rejected and the rebase failed: {output[:200] or first[:200]}"
    code, output = _git(repo, "push", "--quiet", "origin", "HEAD")
    if code == 0:
        return "origin, after one rebase", ""
    return "", f"push failed: {output[:200] or first[:200]}"


def run(opts):
    dry = bool(opts.get("dry_run"))
    push = bool(opts.get("push"))
    force = bool(opts.get("force"))
    title = f"host-manager register{' (dry run)' if dry else ''}"

    def fail(message, code=1):
        print(f"{title}\n{message}")
        print(f"\nexit {code}")
        return code

    try:
        data = config.load()
    except config.ConfigMissing as exc:
        print(f"{title}\n  no config on this machine: {exc}\n"
              "  run python3 scripts/setup.py once, then register again")
        print("\nexit 2")
        return 2

    paths = config.resolve_paths(data)
    name, why = _name(opts, data)
    if not name:
        return fail(why)
    os_code = config.machine_os()
    if not os_code:
        return fail("  unsupported operating system; expected Linux, macOS or Windows")
    runtime = str(data.get("runtime") or "").strip() or config.default_runtime(os_code)
    repo, note, why = _repository(opts, data, paths)
    if why:
        return fail(why)
    if repo is None:
        print(title)
        print(_line("cloned", note))
        print("\nnothing checked: no repository means no schema to check against")
        print("\nexit 0")
        return 0

    try:
        spec = schema.load(repo)
    except schema.SchemaMissing as exc:
        return fail(f"  {exc}")

    payload = _payload(name, data, os_code, runtime)
    found = schema.problems(payload, spec)
    if found:
        print(f"{title}\n  {repo}\n  {name} does not fit the schema there")
        for line in found:
            print(f"  {line}")
        print("\nnothing written")
        print("\nexit 1")
        return 1

    relative = pathlib.Path("hosts") / name / "host.json"
    target = repo / relative
    remote = str(opts.get("remote") or data.get("hosts_remote") or "").strip()

    print(title)
    print(_line("repo", repo))
    if note:
        print(_line("cloned", note))
    print(_line("file", relative))
    print(_line("host", name))
    print(_line("os", os_code))
    print(_line("runtime", runtime))
    print(_line("exported", _counts(payload)))

    old = None
    if target.is_file():
        try:
            old = json.loads(target.read_text(encoding="utf-8"))
        except ValueError as exc:
            return fail(f"  {relative} is not valid JSON: {exc}\n"
                        "  fix or remove that file, or pass --force to write over it")
        if old == payload:
            print("\nalready registered, no change")
            if dry:
                print("\nexit 0")
                return 0
            remembered = _remember(data, name, repo, remote)
            if remembered:
                print(_line("config", f"saved {remembered}"))
            print("\nexit 0")
            return 0
        if not force:
            print("\nthis machine would change its registered host file")
            for line in _difference(old, payload):
                print(line)
            print("\nrefusing to overwrite: --force writes this version")
            print("\nexit 1")
            return 1
        print("\noverwriting the registered host file")
        for line in _difference(old, payload):
            print(line)

    if dry:
        print(f"\nwould write  {relative}")
        print("\nexit 0")
        return 0

    try:
        ident = identity.resolve(data, host=name)
    except identity.IdentityError as exc:
        return fail(f"  {exc}", exc.code)
    identity_args = identity.git_args(ident)

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\n{_line('written', relative)}")

    code, output = _git(repo, "add", "--", relative.as_posix())
    if code != 0:
        return fail(f"  git add failed: {output[:200]}")
    code, output = _git(repo, *identity_args, "commit", "--quiet", "-m",
                        f"hosts: register {name}", "--", relative.as_posix())
    if code != 0:
        return fail(f"  git commit failed: {output[:200]}")
    print(_line("signed", f"{ident['name']} <{ident['email']}>"))
    print(_line("committed", f"hosts: register {name}"))

    pushed, problem = ("", "")
    if push:
        pushed, problem = _push(repo, identity_args)
        print(_line("pushed", pushed or "no"))
    else:
        print(_line("pushed", "no, the commit stays local; --push sends it"))

    remembered = _remember(data, name, repo, remote)
    if remembered:
        print(_line("config", f"saved {remembered}"))

    if problem:
        print(f"\n{problem}\nthe file is committed here, the remote does not have it yet")
        print("\nexit 1")
        return 1
    print("\nexit 0")
    return 0
