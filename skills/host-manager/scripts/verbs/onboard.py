"""Print the four values a new host needs, from this host's config.

`hm onboard --host <name>` prints the host slug, config path, shared root
and hosts remote, and names the README section "First clone on an OpenBot
host". The ordered steps stay in that section. This command writes nothing.

Exit codes: 0 printed, 1 error or bad usage, 2 setup required (missing config
or no host name to fill).
"""

import pathlib

import config
import docker


def _repo_name(remote):
    tail = remote.rstrip("/").rsplit("/", 1)[-1]
    if tail.endswith(".git"):
        tail = tail[:-4]
    return tail


def run(opts):
    title = "host-manager onboard"
    try:
        data = config.load()
    except config.ConfigMissing as exc:
        print(f"{title}\n  no config on this machine: {exc}\n"
              "  run python3 scripts/setup.py once, then onboard again\n\nexit 2")
        return 2

    host = str(opts.get("host") or data.get("host_name") or "").strip()
    if not host:
        print(f"{title}\n  ASK: name the host; pass --host <name>\n"
              "  or set host_name in the config first.\n\nexit 2")
        return 2
    if docker.CONTAINER.match(host):
        print(f"{title}\n  host name {host!r} looks like a container id; "
              "pass --host <name>\n\nexit 1")
        return 1
    if not docker.SLUG.match(host):
        print(f"{title}\n  host slug {host!r} must be lowercase letters, digits and hyphens "
              "(2-31 chars)\n\nexit 1")
        return 1

    paths = config.resolve_paths(data)
    shared_root = paths.get("shared_root") or ""
    if not shared_root:
        print(f"{title}\n  shared_root is empty in the config; set it with setup.py\n\nexit 1")
        return 1
    hosts_remote = str(opts.get("hosts_remote") or data.get("hosts_remote") or "").strip()
    if not hosts_remote:
        print(f"{title}\n  hosts_remote is empty in the config; pass --hosts-remote <url> "
              "or set it with hm register\n\nexit 1")
        return 1
    hosts_repo = _repo_name(hosts_remote)
    if not hosts_repo:
        print(f"{title}\n  hosts_remote {hosts_remote!r} names no repository\n\nexit 1")
        return 1

    print(
        'Follow "First clone on an OpenBot host" in the openbot-skills README. '
        "These values are already known on this host:\n"
        "\n"
        f"- host: {host}\n"
        f"- config path: {pathlib.Path(config.config_path()).expanduser()}\n"
        f"- shared root: {shared_root}\n"
        f"- hosts remote: {hosts_remote} (repository {hosts_repo})"
    )
    return 0
