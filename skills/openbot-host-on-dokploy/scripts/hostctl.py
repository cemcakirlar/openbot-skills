#!/usr/bin/env python3
"""Create an OpenBot host on Dokploy and register it to the owner's account.

Four subcommands, each one step of the flow, all over the panel API:

    hostctl.py create   --name test02 --project "Open Bot"
    hostctl.py register --name test02 --claim-stdin   # claim arrives on stdin, never via a saved file
    hostctl.py status   --name test02
    hostctl.py rename   --name "Test 02" --slug test02

`register` reads the claim from standard input only: never from an argument,
never from the environment, never from a file in the repository. A claim works
once, for about 15 minutes, and is deleted inside the container as soon as it
has been used.

The template lives in github.com/cemcakirlar/openbot-hosts (docker/), and every
host app points at the same compose path, so nothing here names a host except
the app name.
"""
import argparse
import json
import os
import re
import shlex
import sys
import time

import container_ops as ops
from dokploy_api import (Api, ApiError, compose_names, find_compose,
                         resolve_environment, resolve_project, resolve_provider)

TEMPLATE = {
    "sourceType": "github",
    "owner": "cemcakirlar",
    "repository": "openbot-hosts",
    "branch": "main",
    "composePath": "./docker/docker-compose.yml",
    "composeType": "docker-compose",
    "enableSubmodules": False,
}

# compose.create accepts the git fields and drops them, so they are written
# again on the created record, and read back to prove it stuck.
RECONCILE = ("sourceType", "githubId", "owner", "repository", "branch",
             "composePath", "composeType", "triggerType", "enableSubmodules",
             "env", "autoDeploy", "watchPaths")


TR_FOLD = str.maketrans("\u00e7\u011f\u0131\u00f6\u015f\u00fc\u00c7\u011e\u0130\u00d6\u015e\u00dc",
                    "cgiosuCGIOSU")


def slugify(text):
    """Turn a display name into a Dokploy app slug: osman ve kardesleri."""
    folded = text.translate(TR_FOLD).lower()
    slug = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    return re.sub(r"-{2,}", "-", slug)


def pad_tail(length):
    """Numeric tail that lifts a short name over the product's 6 character floor."""
    return str(1).zfill(6 - length)


def account_name(display):
    """The name the host signs in with: the slug, always a valid public hostname.

    Signing in with the display name works too, but a slug is never ambiguous,
    so login uses it and the display name is applied right after with
    ``openbot name``.
    """
    slug = slugify(display)
    if len(slug) < 6:
        slug += pad_tail(len(slug))
    return slug


def names_for(args):
    display = " ".join(args.name.split())
    if not display:
        die("--name is empty")
    if len(slugify(display)) < 6:
        display += pad_tail(len(slugify(display)))
    if len(display) > 32:
        die(f"'{display}' is {len(display)} characters; the account shows at most 32")
    if len(slugify(display)) > 32:
        die(f"'{display}' becomes a {len(slugify(display))}-character server name; the account shows at most 32")
    slug = args.slug or slugify(display)
    if not slug:
        die(f"'{display}' has no letters or digits to build an app name from")
    server = args.server_name or account_name(display)
    if not 6 <= len(server) <= 32:
        die(f"server name '{server}' must be 6 to 32 characters")
    return display, slug, server


def die(message, code=1):
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(code)


def reconcile(api, compose_id, payload):
    update = {"composeId": compose_id}
    update.update({key: payload[key] for key in RECONCILE if key in payload})
    api.post("compose.update", update)
    record = api.get("compose.one", composeId=compose_id)
    wrong = [f"{key}: wanted {payload[key]!r}, got {record.get(key)!r}"
             for key in RECONCILE
             if key in payload and record.get(key) != payload[key]]
    if wrong:
        print("warning: the panel did not keep:")
        for line in wrong:
            print(f"  {line}")
    return record


def wait_for_deploy(api, compose_id, minutes):
    deadline = time.time() + minutes * 60
    last = None
    while time.time() < deadline:
        record = api.get("compose.one", composeId=compose_id)
        status = record.get("composeStatus")
        if status != last:
            print(f"  deploy status: {status}", flush=True)
            last = status
        if status in ("done", "error"):
            return status, record
        time.sleep(10)
    return "timeout", api.get("compose.one", composeId=compose_id)


def resolve_target(api, app_name=None, compose_id=None):
    """Find the compose app by name or id, and the container it runs."""
    if compose_id:
        compose = api.get("compose.one", composeId=compose_id)
        app_name = compose.get("name", compose_id)
    else:
        project = resolve_project(api, os.environ.get("HOSTCTL_PROJECT", "Open Bot"))
        compose = find_compose(project, app_name)
        if not compose:
            die(f"no compose app named '{app_name}' in '{project['name']}'")
        compose = api.get("compose.one", composeId=compose["composeId"])
    container = ops.find_container(api, compose["appName"])
    if not container:
        die(f"no container found for app '{compose['appName']}'; deploy it first")
    return compose, container


def cmd_create(args):
    api = Api()
    project = resolve_project(api, args.project)
    environment = resolve_environment(project, args.environment)
    provider = resolve_provider(api, args.provider)

    display, name, server_name = names_for(args)
    if name in compose_names(project):
        die(f"'{name}' already exists in project '{project['name']}'")

    payload = dict(TEMPLATE)
    payload.update({
        "name": name,
        "environmentId": environment["environmentId"],
        "githubId": provider["githubId"],
        "owner": args.owner,
        "repository": args.repository,
        "branch": args.branch,
        "composePath": args.compose_path,
        "env": "",
        "autoDeploy": False,
        "watchPaths": [],
        "triggerType": "push",
    })

    print(f"creating '{name}' in '{project['name']}' from {args.owner}/{args.repository}")
    print(f"  display name  {display}")
    print(f"  account name  {server_name}")
    created = api.post("compose.create", payload)
    compose_id = created.get("composeId") or created.get("id")
    if not compose_id:
        die(f"create returned no composeId: {str(created)[:300]}")
    record = reconcile(api, compose_id, payload)
    app_name = record.get("appName")
    print(f"  composeId {compose_id}")
    print(f"  appName   {app_name}")
    print(f"  container {app_name}-openbot-1")
    print(f"  volume    {app_name}_openbot_data")

    status = record.get("composeStatus")
    if args.deploy:
        print(f"deploying, waiting up to {args.wait} minutes")
        api.post("compose.deploy", {"composeId": compose_id})
        status, record = wait_for_deploy(api, compose_id, args.wait)
        app_name = record.get("appName") or app_name

    result = {"name": name, "composeId": compose_id, "appName": app_name,
              "composeStatus": status,
              "container": f"{app_name}-openbot-1" if app_name else None,
              "volume": f"{app_name}_openbot_data" if app_name else None}
    if args.deploy:
        container = ops.find_container(api, app_name) if app_name else None
        result["running"] = bool(container and container.get("state") == "running")
        result["containerId"] = (container or {}).get("containerId")
    if args.json:
        print(json.dumps(result))
    else:
        print(f"status {status}" + (f", running {result['running']}"
                                    if "running" in result else ""))
    return result


def blank(api, container_id, paths):
    """Remove helper files, or empty them when deletion is unavailable.

    `docker cp` leaves them root owned, and the file the command writes its
    own output into must be writable by the container user, so a deleted file
    is the only safe end state.
    """
    for path in paths:
        try:
            api.post("docker.deleteContainerFile",
                     {"containerId": container_id, "path": path})
            continue
        except ApiError:
            pass
        try:
            ops.write_file(api, container_id, path, "")
        except ApiError as error:
            print(f"warning: could not clear {path}: {error}", file=sys.stderr)


def read_claim(timeout_note=True):
    if sys.stdin.isatty():
        die("pipe the claim in: ... --claim-stdin "
            "(a claim is short lived, must not be saved to a file, and must not be typed into a shell history)")
    claim = sys.stdin.read().strip()
    if not claim:
        die("no claim on standard input")
    return claim


RENAME_SCRIPT = """#!/bin/bash
openbot name "$1" 2>&1
echo "--- status ---"
openbot status 2>&1
"""


def shows_name(output, name):
    return re.search(rf"^Server: {re.escape(name)}\b", output, re.MULTILINE) is not None


def apply_display_name(api, container_id, compose_id, service_name, display,
                       timeout):
    """Set the free-text name the account shows.

    The account name and the hostname are separate: `openbot name` accepts
    spaces, upper case and Turkish letters, and the host keeps its address.
    """
    output = ops.run_script(api, container_id, compose_id, service_name,
                            RENAME_SCRIPT, args=shlex.quote(display),
                            timeout=timeout)
    blank(api, container_id, ("/tmp/hostctl-run.sh", ops.OUT_PATH))
    return output


def registration_state(output, server_name):
    """Judge only what the host reports after login, never the stale before block."""
    before_after, marker, after = output.partition("== after ==")
    if not marker:
        return False
    login_ok = re.search(r"^login exit=0$", before_after, re.MULTILINE) is not None
    signed_out = "signed out" in after
    named = re.search(rf"^Server: {re.escape(server_name)}\b", after, re.MULTILINE) is not None
    return login_ok and named and not signed_out


def cmd_register(args):
    api = Api()
    display, slug, default_server = names_for(args)
    compose, container = resolve_target(api, slug, args.compose_id)
    if container.get("state") != "running":
        die(f"container of '{compose['name']}' is {container.get('state')}; start it first")

    server_name = default_server
    claim = read_claim()

    script = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "register.sh")).read()
    ops.write_file(api, container["containerId"], "/tmp/hostctl-claim.txt", claim)
    print(f"registering '{server_name}' on {compose['appName']}")
    try:
        output = ops.run_script(api, container["containerId"], compose["composeId"],
                                args.service_name, script, args=server_name,
                                timeout=args.timeout)
    finally:
        # The file is root owned, so the openbot user inside cannot delete it in
        # a sticky /tmp. The API can, and this is the only write that matters.
        blank(api, container["containerId"], ("/tmp/hostctl-claim.txt",
                                              "/tmp/hostctl-run.sh",
                                              ops.OUT_PATH))
    print(output.rstrip())

    if not registration_state(output, server_name):
        print("result: NOT registered, the host still reports the old state", file=sys.stderr)
        return False
    print(f"result: registered as '{server_name}'")

    if display != server_name:
        print(f"setting the display name '{display}'")
        renamed = apply_display_name(api, container["containerId"],
                                     compose["composeId"], args.service_name,
                                     display, args.timeout)
        print(renamed.replace("== done ==", "").rstrip())
        if not shows_name(renamed, display):
            print(f"result: signed in, but the display name is still '{server_name}'",
                  file=sys.stderr)
            return False
        print(f"result: the account shows '{display}'")
    return True


def cmd_status(args):
    api = Api()
    slug = args.slug or (slugify(args.name) if args.name else None)
    compose, container = resolve_target(api, slug, args.compose_id)
    script = "#!/bin/bash\nopenbot status 2>&1\n"
    output = ops.run_script(api, container["containerId"], compose["composeId"],
                            args.service_name, script, timeout=args.timeout)
    blank(api, container["containerId"], ("/tmp/hostctl-run.sh", ops.OUT_PATH))
    print(output.replace("== done ==", "").rstrip())
    return True


def cmd_rename(args):
    """Change only the name the account shows; the hostname stays as it is."""
    api = Api()
    display, slug, _ = names_for(args)
    compose, container = resolve_target(api, slug, args.compose_id)
    if container.get("state") != "running":
        die(f"container of '{compose['name']}' is {container.get('state')}; start it first")
    print(f"setting display name '{display}' on '{compose['appName']}'")
    output = apply_display_name(api, container["containerId"],
                                compose["composeId"], args.service_name,
                                display, args.timeout)
    print(output.replace("== done ==", "").rstrip())
    if not shows_name(output, display):
        print("result: the host did not take the new name", file=sys.stderr)
        return False
    print(f"result: the account shows '{display}'")
    return True


def main():
    parser = argparse.ArgumentParser(description="Create and register OpenBot hosts on Dokploy.")
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create", help="create the compose app and deploy it")
    create.add_argument("--name", required=True, help="display name, free text")
    create.add_argument("--slug", help="app slug, default from the display name")
    create.add_argument("--server-name", help="account name, default the display name padded to 6")
    create.add_argument("--project", default="Open Bot")
    create.add_argument("--environment")
    create.add_argument("--provider")
    create.add_argument("--owner", default=TEMPLATE["owner"])
    create.add_argument("--repository", default=TEMPLATE["repository"])
    create.add_argument("--branch", default=TEMPLATE["branch"])
    create.add_argument("--compose-path", default=TEMPLATE["composePath"])
    create.add_argument("--deploy", action=argparse.BooleanOptionalAction, default=True)
    create.add_argument("--wait", type=int, default=20, help="minutes for the build")
    create.add_argument("--json", action="store_true")
    create.set_defaults(func=cmd_create)

    register = sub.add_parser("register", help="sign the host in with a one-time claim")
    register.add_argument("--name", help="display name, the same text given to create")
    register.add_argument("--slug", help="app slug, default from the display name")
    register.add_argument("--compose-id")
    register.add_argument("--server-name", help="account name, default the display name padded to 6")
    register.add_argument("--service-name", default="openbot")
    register.add_argument("--timeout", type=int, default=180)
    register.add_argument("--claim-stdin", action="store_true", required=True)
    register.set_defaults(func=cmd_register)

    status = sub.add_parser("status", help="print openbot status from inside the host")
    status.add_argument("--name")
    status.add_argument("--slug")
    status.add_argument("--server-name")
    status.add_argument("--compose-id")
    status.add_argument("--service-name", default="openbot")
    status.add_argument("--timeout", type=int, default=120)
    status.set_defaults(func=cmd_status)

    rename = sub.add_parser("rename", help="change the name the account shows")
    rename.add_argument("--name", required=True, help="new display name, free text")
    rename.add_argument("--slug", help="app slug, default from the display name")
    rename.add_argument("--server-name")
    rename.add_argument("--compose-id")
    rename.add_argument("--service-name", default="openbot")
    rename.add_argument("--timeout", type=int, default=120)
    rename.set_defaults(func=cmd_rename)

    args = parser.parse_args()
    ok = args.func(args)
    raise SystemExit(0 if ok is not False else 1)


if __name__ == "__main__":
    main()
