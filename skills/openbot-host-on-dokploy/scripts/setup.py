#!/usr/bin/env python3
"""Write this host's config for openbot-host-on-dokploy.

The environment is probed first: DOKPLOY_PANEL supplies the panel address when
it is set, and an existing config keeps its values. Setup asks only for the
three values that cannot be probed: the panel address, the Dokploy project and
the GitHub template repository. Environment, provider, service name, branch,
compose path and the container work folder have working defaults and optional
flags. The panel API key is never stored here.

The config is written outside the skill folder, inside this skill's own folder
in the shared OpenBot config tree at
<Shared>/openbot-config/skills/openbot-host-on-dokploy/config.json, with the
ownership manifest beside it, so an update never erases it and removing that
root leaves no skill trace behind:

    python3 scripts/setup.py
    python3 scripts/setup.py --shared-root PATH
    python3 scripts/setup.py --url https://panel.example.com --project "Open Bot" --template-owner owner --template-repository docker-template
    python3 scripts/setup.py --json

Exit 0 configured, 2 needs one answer from the owner, 1 error.
"""

import argparse
import json
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import config  # noqa: E402


def normalise(value):
    """Return a usable panel address, or "" when the value is not one."""
    url = (value or "").strip().rstrip("/")
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        return ""
    host = url.split("://", 1)[1]
    if len(host) < 3 or "." not in host:
        return ""
    return url


def emit(args, result, line):
    print(json.dumps(result) if args.json else line)


class Parser(argparse.ArgumentParser):
    """Bad usage is a general error (exit 1); exit 2 means an answer is needed."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def main(argv):
    parser = Parser()
    parser.add_argument("--shared-root",
                        help="the host's Shared folder, holding openbot-config")
    parser.add_argument("--url", help="panel address, for example https://panel.example.com")
    parser.add_argument("--project", help="Dokploy project that receives hosts")
    parser.add_argument("--environment", help="environment inside the project, empty means its default")
    parser.add_argument("--provider", help="GitHub provider name or id, empty picks the only one")
    parser.add_argument("--service-name", help="compose service name, default openbot")
    parser.add_argument("--container-work-dir", help="helper file folder inside the host container")
    parser.add_argument("--template-owner", help="GitHub owner or organisation of the template repo")
    parser.add_argument("--template-repository", help="GitHub repository holding the Docker template")
    parser.add_argument("--branch", help="template branch, default main")
    parser.add_argument("--compose-path", help="compose file path inside the template repo")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.shared_root:
        os.environ["OPENBOT_SHARED_DIR"] = os.path.expanduser(args.shared_root)
    try:
        path = config.config_path()
    except config.ConfigMissing as exc:
        ask = (f"ASK: where is this host's Shared folder? ({exc}). "
               "Run `python3 scripts/setup.py --shared-root <Shared path>` with the answer.")
        emit(args, {"status": "shared_root_needed", "ask": ask[5:]}, ask)
        return 2
    try:
        values = config.merge(config.read_raw(path))
    except config.ConfigMissing as exc:
        print(f"config exists but is unusable: {exc}")
        return 1

    if args.url is not None:
        url = normalise(args.url)
        if not url:
            print(f"not a panel address: {args.url}")
            return 1
        values["panel_url"] = url
    for name in ("project", "environment", "provider", "service_name",
                 "container_work_dir"):
        value = getattr(args, name)
        if value is not None:
            values[name] = value
    template_flags = {
        "owner": args.template_owner,
        "repository": args.template_repository,
        "branch": args.branch,
        "compose_path": args.compose_path,
    }
    for key, value in template_flags.items():
        if value is not None:
            values["template"][key] = value

    if not values["panel_url"]:
        probed = normalise(os.environ.get("DOKPLOY_PANEL"))
        if probed:
            values["panel_url"] = probed
    if not values["panel_url"]:
        print("ASK: the Dokploy panel address, passed as --url https://panel.example.com")
        return 2
    if not normalise(values["panel_url"]):
        print(f"not a panel address: {values['panel_url']}")
        return 1
    values["panel_url"] = normalise(values["panel_url"])
    if not str(values.get("project", "")).strip():
        print("ASK: the Dokploy project that holds the host apps, passed as --project <name>")
        return 2
    values["project"] = str(values["project"]).strip()
    template = values["template"]
    if not str(template.get("owner", "")).strip() or not str(template.get("repository", "")).strip():
        print("ASK: the GitHub owner and repository holding the Docker template, "
              "passed as --template-owner <owner> --template-repository <repository>")
        return 2
    for key in ("owner", "repository", "branch", "compose_path", "compose_type"):
        template[key] = str(template.get(key, "")).strip()
    if not template["owner"] or not template["repository"] or not template["branch"] or not template["compose_path"]:
        print("error: template owner, repository, branch and compose path must not be empty")
        return 1
    values["service_name"] = str(values.get("service_name") or "openbot").strip()
    work_dir = str(values.get("container_work_dir") or "").strip()
    if not work_dir.startswith("/"):
        print(f"error: container work folder must be an absolute path inside the host container, got {work_dir!r}")
        return 1
    values["container_work_dir"] = work_dir.rstrip("/") or "/"

    written = config.save(values)
    config.write_manifest()
    emit(args, {"status": "written", "config": str(written), "values": values},
         f"written: {written}\n"
         f"panel {values['panel_url']}, project {values['project']}, "
         f"template {template['owner']}/{template['repository']}@{template['branch']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
