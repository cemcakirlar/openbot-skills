#!/usr/bin/env python3
"""Create an OpenBot host on Dokploy and register it to the owner's account.

Subcommands, each one step of the host lifecycle, all over the panel API:

    hostctl.py create   --name test02 --compose-path ./hosts/test02/docker/docker-compose.yml
    hostctl.py register --name test02 --claim-stdin   # claim arrives on stdin, never via a saved file
    hostctl.py status   --name test02
    hostctl.py rename   --name "Test 02" --slug test02
    hostctl.py logout   --slug test02                # sign out of the OpenBot account
    hostctl.py delete   --slug test02 --logout --delete-volumes   # remove the Dokploy app

The panel address, project, template repository, service name and container
work folder come from the skill config. The compose path is never a config
value and has no default docker folder: `create` requires `--compose-path` and
fails before touching the panel when it is missing. Run scripts/setup.py once
on a new machine. Flags override config values for one call.

`register` reads the claim from standard input only: never from an argument,
never from the environment, never from a file in the repository. A claim works
once, for about 15 minutes, and is deleted inside the container as soon as it
has been used.

Exit codes: 0 done, 1 error or bad usage, 2 setup or vault key needed.
"""
import argparse
import json
import os
import re
import sys
import time

import config
import container_ops as ops
from dokploy_api import (Api, ApiError, compose_names, find_compose,
                         resolve_environment, resolve_project, resolve_provider)

# compose.create accepts the git fields and drops them, so they are written
# again on the created record, and read back to prove it stuck.
RECONCILE = ("sourceType", "githubId", "owner", "repository", "branch",
             "composePath", "composeType", "triggerType", "enableSubmodules",
             "env", "autoDeploy", "watchPaths")


TR_FOLD = str.maketrans("\u00e7\u011f\u0131\u00f6\u015f\u00fc\u00c7\u011e\u0130\u00d6\u015e\u00dc",
                    "cgiosuCGIOSU")


class Parser(argparse.ArgumentParser):
    """Bad usage is a general error (exit 1); exit 2 means setup is needed."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def load_cfg():
    try:
        return config.load()
    except config.ConfigMissing as exc:
        die(f"config is missing or incomplete ({exc}); run: python3 scripts/setup.py",
            code=2)


def template_fields(cfg, compose_path):
    """Git fields every new host app receives, plus the explicit compose path."""
    template = cfg["template"]
    return {
        "sourceType": "github",
        "owner": template["owner"],
        "repository": template["repository"],
        "branch": template["branch"],
        "composePath": compose_path,
        "composeType": template.get("compose_type") or "docker-compose",
        "enableSubmodules": False,
    }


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


def resolve_compose(api, cfg, app_name=None, compose_id=None):
    """Find the compose app by id or name, without requiring a container."""
    if compose_id:
        return api.get("compose.one", composeId=compose_id)
    project = resolve_project(api, cfg["project"])
    compose = find_compose(project, app_name)
    if not compose:
        die(f"no compose app named '{app_name}' in '{project['name']}'")
    return api.get("compose.one", composeId=compose["composeId"])


def resolve_target(api, cfg, app_name=None, compose_id=None):
    """Find the compose app by name or id, and the container it runs."""
    compose = resolve_compose(api, cfg, app_name, compose_id)
    container = ops.find_container(api, compose.get("appName"), compose.get("name"))
    if not container:
        die(f"no container found for app '{compose['appName']}'; deploy it first")
    return compose, container


def cmd_create(args):
    compose_path = str(getattr(args, "compose_path", None) or "").strip()
    if not compose_path:
        die("--compose-path is required: there is no default docker folder.\n"
            "  pass the compose file inside the template repository, for example:\n"
            "  --compose-path ./hosts/<name>/docker/docker-compose.yml")
    cfg = load_cfg()
    api = Api(panel=cfg["panel_url"])
    project = resolve_project(api, args.project or cfg["project"])
    environment_name = args.environment if args.environment is not None else (cfg.get("environment") or None)
    environment = resolve_environment(project, environment_name)
    provider_name = args.provider if args.provider is not None else (cfg.get("provider") or None)
    provider = resolve_provider(api, provider_name)

    display, name, server_name = names_for(args)
    if name in compose_names(project):
        die(f"'{name}' already exists in project '{project['name']}'")

    template = template_fields(cfg, compose_path)
    owner = args.owner if args.owner is not None else template["owner"]
    repository = args.repository if args.repository is not None else template["repository"]
    branch = args.branch if args.branch is not None else template["branch"]
    service_name = cfg["service_name"]

    payload = dict(template)
    payload.update({
        "name": name,
        # compose.update strips appName, so the base name is set only on create.
        "appName": f"openbot-{name}",
        "environmentId": environment["environmentId"],
        "githubId": provider["githubId"],
        "owner": owner,
        "repository": repository,
        "branch": branch,
        "composePath": compose_path,
        "env": "",
        "autoDeploy": False,
        "watchPaths": [],
        "triggerType": "push",
    })

    print(f"creating '{name}' in '{project['name']}' from {owner}/{repository}")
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
    print(f"  volume    {app_name}_openbot_data")

    status = record.get("composeStatus")
    container = None
    if args.deploy:
        print(f"deploying, waiting up to {args.wait} minutes")
        api.post("compose.deploy", {"composeId": compose_id})
        status, record = wait_for_deploy(api, compose_id, args.wait)
        app_name = record.get("appName") or app_name
        container = ops.find_container(api, app_name, name) if app_name else None
        if container:
            print(f"  container {container.get('name')} ({container.get('state')})")
        else:
            print("  container not found after deploy")

    result = {"name": name, "composeId": compose_id, "appName": app_name,
              "composeStatus": status,
              "container": (container or {}).get("name") or (
                  f"{app_name}-{service_name}-1" if app_name else None),
              "volume": f"{app_name}_openbot_data" if app_name else None}
    if args.deploy:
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


def blank_helpers(api, container_id, work_dir):
    paths = ops.helper_paths(work_dir)
    blank(api, container_id, (paths["claim"], paths["run"], paths["out"]))


def read_claim(timeout_note=True):
    if sys.stdin.isatty():
        die("pipe the claim in: ... --claim-stdin "
            "(a claim is short lived, must not be saved to a file, and must not be typed into a shell history)")
    claim = sys.stdin.read().strip()
    if not claim:
        die("no claim on standard input")
    return claim


RENAME_SCRIPT = """openbot name "$1" 2>&1
echo "--- status ---"
openbot status 2>&1
"""

LOGOUT_SCRIPT = "openbot logout 2>&1\n"
STATUS_SCRIPT = "openbot status 2>&1\n"
SIGNED_OUT = "Account: signed out"


def shows_name(output, name):
    return re.search(rf"^Server: {re.escape(name)}\b", output, re.MULTILINE) is not None


def apply_display_name(api, container_id, compose_id, service_name, display,
                       timeout, work_dir):
    """Set the free-text name the account shows.

    The account name and the hostname are separate: `openbot name` accepts
    spaces, upper case and Turkish letters, and the host keeps its address.
    """
    try:
        return ops.run_script(api, container_id, compose_id, service_name,
                              RENAME_SCRIPT, work_dir,
                              args=[display], timeout=timeout)
    finally:
        blank_helpers(api, container_id, work_dir)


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
    cfg = load_cfg()
    api = Api(panel=cfg["panel_url"])
    display, slug, default_server = names_for(args)
    compose, container = resolve_target(api, cfg, slug, args.compose_id)
    if container.get("state") != "running":
        die(f"container of '{compose['name']}' is {container.get('state')}; start it first")

    service_name = args.service_name or cfg["service_name"]
    work_dir = cfg["container_work_dir"]
    paths = ops.helper_paths(work_dir)
    server_name = default_server
    claim = read_claim()

    script = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "register.sh")).read()
    ops.write_file(api, container["containerId"], paths["claim"], claim)
    print(f"registering '{server_name}' on {compose['appName']}")
    try:
        output = ops.run_script(api, container["containerId"], compose["composeId"],
                                service_name, script, work_dir,
                                args=[server_name, paths["claim"]],
                                timeout=args.timeout)
    finally:
        # The file is root owned, so the container user cannot unlink it. The
        # API can, and this is the only write that matters.
        blank_helpers(api, container["containerId"], work_dir)
    print(output.rstrip())

    if not registration_state(output, server_name):
        print("result: NOT registered, the host still reports the old state", file=sys.stderr)
        return False
    print(f"result: registered as '{server_name}'")

    if display != server_name:
        print(f"setting the display name '{display}'")
        renamed = apply_display_name(api, container["containerId"],
                                     compose["composeId"], service_name,
                                     display, args.timeout, work_dir)
        print(renamed.replace("== done ==", "").rstrip())
        if not shows_name(renamed, display):
            print(f"result: signed in, but the display name is still '{server_name}'",
                  file=sys.stderr)
            return False
        print(f"result: the account shows '{display}'")
    return True


def cmd_status(args):
    cfg = load_cfg()
    api = Api(panel=cfg["panel_url"])
    slug = args.slug or (slugify(args.name) if args.name else None)
    compose, container = resolve_target(api, cfg, slug, args.compose_id)
    service_name = args.service_name or cfg["service_name"]
    work_dir = cfg["container_work_dir"]
    try:
        output = ops.run_script(api, container["containerId"], compose["composeId"],
                                service_name, STATUS_SCRIPT, work_dir, timeout=args.timeout)
    finally:
        blank_helpers(api, container["containerId"], work_dir)
    print(output.replace("== done ==", "").rstrip())
    return True


def cmd_rename(args):
    """Change only the name the account shows; the hostname stays as it is."""
    cfg = load_cfg()
    api = Api(panel=cfg["panel_url"])
    display, slug, _ = names_for(args)
    compose, container = resolve_target(api, cfg, slug, args.compose_id)
    if container.get("state") != "running":
        die(f"container of '{compose['name']}' is {container.get('state')}; start it first")
    service_name = args.service_name or cfg["service_name"]
    work_dir = cfg["container_work_dir"]
    print(f"setting display name '{display}' on '{compose['appName']}'")
    output = apply_display_name(api, container["containerId"],
                                compose["composeId"], service_name,
                                display, args.timeout, work_dir)
    print(output.replace("== done ==", "").rstrip())
    if not shows_name(output, display):
        print("result: the host did not take the new name", file=sys.stderr)
        return False
    print(f"result: the account shows '{display}'")
    return True


def sign_out_host(api, container_id, compose_id, service_name, work_dir, timeout):
    """Run openbot logout inside a running host container and verify signed out."""
    try:
        before = ops.run_script(api, container_id, compose_id, service_name,
                                STATUS_SCRIPT, work_dir, timeout=timeout)
        if SIGNED_OUT in before:
            print("  already signed out")
            return True
        output = ops.run_script(api, container_id, compose_id, service_name,
                                LOGOUT_SCRIPT, work_dir, timeout=timeout)
        print(output.replace("== done ==", "").rstrip())
        after = ops.run_script(api, container_id, compose_id, service_name,
                               STATUS_SCRIPT, work_dir, timeout=timeout)
        return SIGNED_OUT in after
    finally:
        blank_helpers(api, container_id, work_dir)


def cmd_logout(args):
    """Sign the host out of the OpenBot account; the Dokploy app stays in place."""
    cfg = load_cfg()
    api = Api(panel=cfg["panel_url"])
    slug = args.slug or (slugify(args.name) if args.name else None)
    if not slug and not args.compose_id:
        die("give --name, --slug or --compose-id")
    compose, container = resolve_target(api, cfg, slug, args.compose_id)
    if container.get("state") != "running":
        die(f"container of '{compose['name']}' is {container.get('state')}; start it first")
    service_name = args.service_name or cfg["service_name"]
    work_dir = cfg["container_work_dir"]
    print(f"signing out '{compose['name']}' on '{compose['appName']}'")
    if not sign_out_host(api, container["containerId"], compose["composeId"],
                         service_name, work_dir, args.timeout):
        print("result: NOT signed out; the host still reports an account", file=sys.stderr)
        return False
    print(f"result: '{compose['name']}' is signed out")
    return True


def cmd_delete(args):
    """Delete the compose app from Dokploy; logout and volume removal are explicit."""
    cfg = load_cfg()
    api = Api(panel=cfg["panel_url"])
    slug = args.slug or (slugify(args.name) if args.name else None)
    if not slug and not args.compose_id:
        die("give --name, --slug or --compose-id")
    compose = resolve_compose(api, cfg, slug, args.compose_id)
    compose_id = compose["composeId"]
    app_name = compose.get("appName")
    name = compose.get("name")
    if args.logout:
        container = ops.find_container(api, app_name, name) if app_name else None
        if container and container.get("state") == "running":
            service_name = args.service_name or cfg["service_name"]
            work_dir = cfg["container_work_dir"]
            print(f"signing out '{name}' on '{app_name}' before delete")
            if not sign_out_host(api, container["containerId"], compose_id,
                                 service_name, work_dir, args.timeout):
                die("logout did not finish; app was not deleted")
        else:
            print(f"note: no running container for '{name}', skipping logout before delete")
    suffix = " with its volumes" if args.delete_volumes else " (volumes left in place)"
    print(f"deleting compose app '{name}' ({app_name}){suffix}")
    api.post("compose.delete", {"composeId": compose_id,
                                "deleteVolumes": bool(args.delete_volumes)})
    deadline = time.time() + 60
    gone = False
    containers = []
    while time.time() < deadline:
        try:
            api.get("compose.one", composeId=compose_id)
            gone = False
        except ApiError as exc:
            if exc.status != 404:
                raise
            gone = True
        containers = ops.list_containers(api, app_name, name) if app_name else []
        if gone and not containers:
            break
        time.sleep(2)
    if not gone:
        print("result: NOT deleted; the panel still answers for the compose app", file=sys.stderr)
        return False
    if containers:
        print(f"warning: {len(containers)} container(s) still reported for '{app_name}'", file=sys.stderr)
        return False
    print(f"result: '{name}' removed from Dokploy"
          + (" with its volumes" if args.delete_volumes else "; volumes left in place"))
    return True


def main():
    parser = Parser(description="Create and register OpenBot hosts on Dokploy.")
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)

    create = sub.add_parser("create", help="create the compose app and deploy it")
    create.add_argument("--name", required=True, help="display name, free text")
    create.add_argument("--slug", help="app slug, default from the display name")
    create.add_argument("--server-name", help="account name, default the display name padded to 6")
    create.add_argument("--project", help="Dokploy project, default from config")
    create.add_argument("--environment", help="environment inside the project, default from config")
    create.add_argument("--provider", help="Git provider, default from config or the only provider")
    create.add_argument("--owner", help="template repository owner, default from config")
    create.add_argument("--repository", help="template repository name, default from config")
    create.add_argument("--branch", help="template branch, default from config")
    create.add_argument("--compose-path",
                        help="required: compose file path in the template repository; no default")
    create.add_argument("--deploy", action=argparse.BooleanOptionalAction, default=True)
    create.add_argument("--wait", type=int, default=20, help="minutes for the build")
    create.add_argument("--json", action="store_true")
    create.set_defaults(func=cmd_create)

    register = sub.add_parser("register", help="sign the host in with a one-time claim")
    register.add_argument("--name", help="display name, the same text given to create")
    register.add_argument("--slug", help="app slug, default from the display name")
    register.add_argument("--compose-id")
    register.add_argument("--server-name", help="account name, default the display name padded to 6")
    register.add_argument("--service-name", help="compose service name, default from config")
    register.add_argument("--timeout", type=int, default=180)
    register.add_argument("--claim-stdin", action="store_true", required=True)
    register.set_defaults(func=cmd_register)

    status = sub.add_parser("status", help="print openbot status from inside the host")
    status.add_argument("--name")
    status.add_argument("--slug")
    status.add_argument("--server-name")
    status.add_argument("--compose-id")
    status.add_argument("--service-name", help="compose service name, default from config")
    status.add_argument("--timeout", type=int, default=120)
    status.set_defaults(func=cmd_status)

    rename = sub.add_parser("rename", help="change the name the account shows")
    rename.add_argument("--name", required=True, help="new display name, free text")
    rename.add_argument("--slug", help="app slug, default from the display name")
    rename.add_argument("--server-name")
    rename.add_argument("--compose-id")
    rename.add_argument("--service-name", help="compose service name, default from config")
    rename.add_argument("--timeout", type=int, default=120)
    rename.set_defaults(func=cmd_rename)

    logout = sub.add_parser("logout", help="sign the host out of the OpenBot account")
    logout.add_argument("--name")
    logout.add_argument("--slug")
    logout.add_argument("--compose-id")
    logout.add_argument("--service-name", help="compose service name, default from config")
    logout.add_argument("--timeout", type=int, default=120)
    logout.set_defaults(func=cmd_logout)

    delete = sub.add_parser("delete", help="delete the compose app from Dokploy")
    delete.add_argument("--name")
    delete.add_argument("--slug")
    delete.add_argument("--compose-id")
    delete.add_argument("--logout", action="store_true",
                        help="sign the host out of OpenBot before deleting it")
    delete.add_argument("--delete-volumes", action="store_true",
                        help="also remove the compose volumes and the data they hold")
    delete.add_argument("--service-name", help="compose service name, default from config")
    delete.add_argument("--timeout", type=int, default=120)
    delete.set_defaults(func=cmd_delete)

    args = parser.parse_args()
    ok = args.func(args)
    raise SystemExit(0 if ok is not False else 1)


if __name__ == "__main__":
    main()
