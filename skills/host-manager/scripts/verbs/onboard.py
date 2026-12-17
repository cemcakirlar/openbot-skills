"""Print the four values a new host needs, from the template and live config.

`hm onboard --host <name>` reads `references/onboarding-prompt.md` from this
skill and fills `{{host}}`, `{{config_path}}`, `{{shared_root}}`,
`{{hosts_repo}}` and `{{hosts_remote}}` from the command line and this host's
config. The ordered steps stay in the repository README. This command prints
the filled values and writes nothing on the host.

Exit codes: 0 rendered, 1 error or bad usage, 2 setup required (missing config
or no host name to fill).
"""

import pathlib
import re

import config
import docker

TEMPLATE = pathlib.Path(__file__).resolve().parent.parent.parent / "references" / "onboarding-prompt.md"
PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
START = "<!-- template:start -->"
END = "<!-- template:end -->"


def _template_text():
    raw = TEMPLATE.read_text(encoding="utf-8")
    if START not in raw or END not in raw:
        raise ValueError("template boundaries are missing")
    block = raw.split(START, 1)[1].split(END, 1)[0]
    return block.strip("\n")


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
        print(f"{title}\n  ASK: name the host this prompt is for; pass --host <name>\n"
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

    values = {
        "host": host,
        "config_path": str(pathlib.Path(config.config_path()).expanduser()),
        "shared_root": shared_root,
        "hosts_repo": hosts_repo,
        "hosts_remote": hosts_remote,
    }
    try:
        block = _template_text()
    except (OSError, ValueError) as exc:
        print(f"{title}\n  cannot read the template: {exc}\n\nexit 1")
        return 1
    rendered = PLACEHOLDER.sub(lambda match: values.get(match.group(1), match.group(0)), block)
    if "{{" in rendered:
        left = PLACEHOLDER.search(rendered)
        name = left.group(1) if left else "placeholder"
        print(f"{title}\n  the template names {{{{ {name} }}}}, which this command does not fill"
              "\n\nexit 1")
        return 1
    print(rendered)
    return 0
