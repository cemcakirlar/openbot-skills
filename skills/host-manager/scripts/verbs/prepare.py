"""Prepare flow: declare a host before it exists and render its docker folder.

`hm prepare --host <name>` writes `hosts/<name>/host.json` as the empty first
state of that host and, for a docker host, renders `hosts/<name>/docker/` from
`templates/docker/`, committing the host folder together. It is the
pre-registration path for a host that cannot run `hm register` yet: the machine
is created later, and its own `hm register` confirms the file or shows the
difference.

Exit codes: 0 prepared or already current, 1 refused, failed or bad usage,
2 setup required (missing or incomplete config; run `python3 scripts/setup.py`
once).
"""

import json
import pathlib

import config
import docker
import identity
import publish
import register
import schema
import state

SLUG = docker.SLUG
OS_CODES = ("linux", "macos", "windows")


def _line(key, value):
    return f"  {key:<11}{value}"


def _payload(name, agents_root, shared_root, os_code, runtime, state_version):
    """The empty first state of a host that has not registered itself yet."""
    return {
        "schema": register.SCHEMA_VERSION,
        "host": name,
        "os": os_code,
        "runtime": runtime,
        "paths": {"agents_root": agents_root, "shared_root": shared_root},
        "repos": [],
        "accounts": [],
        "checks_disabled": [],
        "state_version": state_version,
    }


def run(opts):
    dry = bool(opts.get("dry_run"))
    push = bool(opts.get("push"))
    force = bool(opts.get("force"))
    title = f"host-manager prepare{' (dry run)' if dry else ''}"

    def fail(message, code=1):
        print(f"{title}\n{message}\n\nexit {code}")
        return code

    try:
        data = config.load()
    except config.ConfigMissing as exc:
        print(f"{title}\n  no config on this machine: {exc}\n"
              "  run python3 scripts/setup.py once, then prepare again\n\nexit 2")
        return 2

    host = str(opts.get("host") or "").strip()
    if not host:
        return fail("  --host <name> is required: prepare declares a host that does not exist yet.\n"
                    "  pass the slug the host will register under, for example: "
                    "bin/hm prepare --host new-host")
    if not SLUG.match(host):
        return fail(f"  host slug {host!r} must be lowercase letters, digits and hyphens (2-31 chars)")

    paths = config.resolve_paths(data)
    repo, why = docker._repository(opts, data, paths)
    if why:
        return fail(why)
    try:
        spec = schema.load(repo)
    except schema.SchemaMissing as exc:
        return fail(f"  {exc}")

    os_code = str(opts.get("os_code") or "").strip() or config.machine_os()
    if os_code not in OS_CODES:
        return fail("  unsupported operating system; expected linux, macos or windows")
    runtime = str(opts.get("runtime") or "").strip() or config.default_runtime(os_code)
    if runtime not in config.RUNTIMES:
        return fail(f"  runtime {runtime!r} is not docker or native")

    configured = data.get("paths") if isinstance(data.get("paths"), dict) else {}
    agents_root = str(opts.get("agents_root") or configured.get("agents_root") or "").strip()
    shared_root = str(opts.get("shared_root") or configured.get("shared_root") or "").strip()
    if not agents_root or not shared_root:
        return fail("  the host file needs both paths; set them in config or pass "
                    "--agents-root and --shared-root")

    version = opts.get("state_version")
    if version is None:
        try:
            version = state.load()["version"]
        except state.StateInvalid as exc:
            return fail(f"  {exc}")
    if not isinstance(version, int) or isinstance(version, bool) or version < 0:
        return fail("  --state-version must be a non-negative integer")

    payload = _payload(host, agents_root, shared_root, os_code, runtime, version)
    found = schema.problems(payload, spec)
    if found:
        print(f"{title}\n  {repo}\n  {host} does not fit the schema there")
        for line in found:
            print(f"  {line}")
        print("\nnothing written")
        print("\nexit 1")
        return 1

    host_rel = pathlib.Path("hosts") / host
    relative = host_rel / "host.json"
    target = repo / relative
    old = None
    if target.exists():
        if not target.is_file():
            return fail(f"  {relative.as_posix()} is not a file")
        try:
            old = json.loads(target.read_text(encoding="utf-8"))
        except ValueError as exc:
            return fail(f"  {relative.as_posix()} is not valid JSON: {exc}\n"
                        "  fix or remove that file, or pass --force to write over it")
        if old != payload and not force:
            print(f"{title}\n  {repo}\n  {relative.as_posix()}")
            print("\nthis host file already exists and differs from the prepared declaration")
            for line in register._difference(old, payload):
                print(line)
            print("\nrefusing to overwrite: --force writes this version")
            print("\nexit 1")
            return 1

    docker_rel = host_rel / "docker"
    folder = repo / docker_rel
    fresh, missing, changed, extra, subfolders = {}, [], [], [], []
    if runtime == "docker":
        if folder.exists() and not folder.is_dir():
            return fail(f"  {docker_rel.as_posix()} is a file, not a folder; remove it by hand")
        try:
            fresh, missing, changed, extra, subfolders = docker._plan(repo, host, folder)
        except docker.TemplateError as exc:
            return fail(f"  {exc}")
        if subfolders:
            return fail(f"  {docker_rel.as_posix()} holds folders this command does not write: "
                        f"{', '.join(subfolders)}; remove them by hand")
    elif folder.exists():
        return fail(f"  {docker_rel.as_posix()} exists, but runtime native carries no docker folder; "
                    "remove it by hand")

    host_change = old != payload
    file_changes = len(missing) + len(changed) + len(extra) if runtime == "docker" else 0

    print(title)
    print(_line("repo", repo))
    print(_line("template", "templates/docker"))
    print(_line("host", host))
    print(_line("os", os_code))
    print(_line("runtime", runtime))
    print(_line("file", relative.as_posix()))

    if not host_change and not file_changes:
        print("\nalready prepared, no change")
        print("\nexit 0")
        return 0

    print()
    if host_change:
        print(f"  {'write' if old is None else 'update'}      {relative.as_posix()}")
        if old is not None:
            for line in register._difference(old, payload):
                print(line)
    for name in missing:
        print(f"  write      {docker_rel.as_posix()}/{name}")
    for name in changed:
        print(f"  update     {docker_rel.as_posix()}/{name}")
    for name in extra:
        print(f"  remove     {docker_rel.as_posix()}/{name}")

    if dry:
        print(f"\nwould touch {int(host_change) + file_changes} file(s), nothing written")
        print("\nexit 0")
        return 0

    try:
        ident = identity.resolve(data, host=data.get("host_name") or host)
    except identity.IdentityError as exc:
        return fail(f"  {exc}", exc.code)
    identity_args = identity.git_args(ident)

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if host_change:
            target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        if runtime == "docker" and (missing or changed or extra):
            folder.mkdir(parents=True, exist_ok=True)
            for name in missing + changed:
                (folder / name).write_bytes(fresh[name])
            for name in extra:
                (folder / name).unlink()
    except OSError as exc:
        return fail(f"  could not write {host_rel.as_posix()}: {exc}")

    code, output = docker._git(repo, "add", "-A", "--", host_rel.as_posix())
    if code != 0:
        return fail(f"  git add failed: {output[:200]}")
    code, output = docker._git(repo, "diff", "--cached", "--quiet", "--", host_rel.as_posix())
    message = ""
    if code == 0:
        print("\nno tracked change to commit")
    else:
        message = f"hosts: prepare {host}"
        code, output = docker._git(repo, *identity_args, "commit", "--quiet", "-m",
                                   message, "--", host_rel.as_posix())
        if code != 0:
            return fail(f"  git commit failed: {output[:200]}")
        print(f"\n{_line('signed', ident['name'] + ' <' + ident['email'] + '>')}")
        print(_line("committed", message))

    problem = ""
    if not push:
        print(_line("pushed", "no, the commit stays local; --push sends it"))
    elif not message:
        print(_line("pushed", "no, nothing new to publish"))
    else:
        label, url, problem = publish.offer(
            repo, host, "prepare", message, ident["name"], identity_args)
        print(_line("pushed", label or "no"))
        if url:
            print(_line("request", url))

    if problem:
        print(f"\n{problem}\nthe files are committed here, the remote does not have them yet")
        print("\nexit 1")
        return 1
    print("\nexit 0")
    return 0
