#!/usr/bin/env python3
"""Offline selftest for helper cleanup, command quoting, lookup and delete.

    python3 scripts/selftest.py

No panel, container or network is touched: the API calls are replaced with
in-memory stubs. Exit 0 passed, 1 failed.
"""

import contextlib
import io
import pathlib
import shlex
import sys
from types import SimpleNamespace

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import container_ops as ops  # noqa: E402
import hostctl  # noqa: E402


def check(label, condition, detail=""):
    if condition:
        print(f"ok   {label}")
        return True
    print(f"FAIL {label}: {detail}")
    return False


def quoting_cases():
    calls = {"written": [], "exec": []}
    original_write, original_exec = ops.write_file, ops.exec_sync
    ops.write_file = lambda api, cid, path, content: calls["written"].append((cid, path, content))
    ops.exec_sync = lambda api, cid, compose_id, service, command, out_path, timeout: (
        calls["exec"].append((cid, compose_id, service, command, out_path, timeout)) or "done\n")

    results = []
    try:
        ops.run_script("api", "cid", "compose", "svc", "echo hi\n", "/work",
                       args=["two words", "it's $HOME"], timeout=12)
        command = calls["exec"][-1][3]
        script_arg = shlex.quote("/work/hostctl-run.sh")
        spaced_arg = shlex.quote("two words")
        quoted_arg = shlex.quote("it's $HOME")
        out_arg = shlex.quote("/work/hostctl-out.txt")
        expected = (f"bash {script_arg} {spaced_arg} {quoted_arg} "
                    f"> {out_arg} 2>&1; echo '== done ==' >> {out_arg}")
        results.append(check("run_script quotes each argument value",
                             command == expected, f"got: {command!r}"))
        results.append(check("quoted values stay one word each",
                             shlex.split(command)[1:4] == [
                                 "/work/hostctl-run.sh", "two words", "it's $HOME"],
                             f"got: {shlex.split(command)!r}"))

        calls["exec"].clear()
        ops.run_script("api", "cid", "compose", "svc", "echo hi\n", "/work")
        command = calls["exec"][-1][3]
        results.append(check("no arguments leaves one space before redirect",
                             command.startswith(f"bash {script_arg} > "),
                             f"got: {command!r}"))

        try:
            ops.run_script("api", "cid", "compose", "svc", "echo hi\n", "/work", args="raw string")
            results.append(check("a shell string is refused", False, "no TypeError raised"))
        except TypeError:
            results.append(check("a shell string is refused", True))
    finally:
        ops.write_file, ops.exec_sync = original_write, original_exec
    return results


def status_cases():
    results = []
    original = (hostctl.load_cfg, hostctl.Api, hostctl.resolve_target,
                hostctl.ops.run_script, hostctl.blank_helpers)
    blanks = []
    calls = []

    class FakeApi:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    def fake_target(api, cfg, slug, compose_id):
        return ({"composeId": "compose-1", "appName": "app"},
                {"containerId": "container-1", "state": "running"})

    def fake_blank(api, container_id, work_dir):
        blanks.append((container_id, work_dir))

    hostctl.load_cfg = lambda: {"panel_url": "https://panel.invalid",
                                "service_name": "svc", "container_work_dir": "/work"}
    hostctl.Api = FakeApi
    hostctl.resolve_target = fake_target
    hostctl.blank_helpers = fake_blank
    args = SimpleNamespace(slug="demo", name=None, compose_id=None,
                           service_name=None, timeout=5)
    try:
        def failing_run(*call_args, **call_kwargs):
            calls.append(call_args)
            raise SystemExit("command did not finish within 5s")

        hostctl.ops.run_script = failing_run
        raised = False
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                hostctl.cmd_status(args)
        except SystemExit:
            raised = True
        results.append(check("status timeout propagates", raised))
        results.append(check("status timeout still blanks helpers",
                             blanks == [("container-1", "/work")], f"got: {blanks!r}"))

        blanks.clear()

        def working_run(*call_args, **call_kwargs):
            calls.append(call_args)
            return "Account: ok\n== done ==\n"

        hostctl.ops.run_script = working_run
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            ok = hostctl.cmd_status(args)
        results.append(check("status success returns True and prints output",
                             ok is True and "Account: ok" in captured.getvalue(),
                             captured.getvalue()))
        results.append(check("status success blanks helpers",
                             blanks == [("container-1", "/work")], f"got: {blanks!r}"))

        blanks.clear()
        seen_args = []

        def capture_run(api, container_id, compose_id, service_name, script, work_dir,
                        args=None, timeout=None):
            seen_args.append(args)
            raise RuntimeError("run failed")

        hostctl.ops.run_script = capture_run
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                hostctl.apply_display_name("api", "container-1", "compose-1", "svc",
                                           "Deniz's Host", 7, "/work")
        except RuntimeError:
            pass
        results.append(check("display name reaches run_script as one argument value",
                             seen_args == [["Deniz's Host"]], f"got: {seen_args!r}"))
        results.append(check("display name failure still blanks helpers",
                             blanks == [("container-1", "/work")], f"got: {blanks!r}"))
    finally:
        (hostctl.load_cfg, hostctl.Api, hostctl.resolve_target,
         hostctl.ops.run_script, hostctl.blank_helpers) = original
    return results


def container_lookup_cases():
    class FakeApi:
        def __init__(self, answers):
            self.answers = answers
            self.calls = []

        def get(self, endpoint, **params):
            if endpoint != "docker.getContainersByAppNameMatch":
                raise AssertionError(endpoint)
            self.calls.append((endpoint, params))
            return self.answers.get(params.get("appName"), [])

    def expected_call(app_name):
        return [("docker.getContainersByAppNameMatch",
                 {"appName": app_name, "appType": "docker-compose"})]

    results = []
    legacy = {"name": "compose-forest", "state": "running", "containerId": "legacy"}
    fixed = {"name": "openbot-demo-home", "state": "running", "containerId": "fixed"}
    stopped = {"name": "openbot-demo-home", "state": "exited", "containerId": "stopped"}

    api = FakeApi({"compose-forest": [fixed]})
    found = ops.find_container(api, "compose-forest", "demo-home")
    results.append(check("stored appName lookup returns fixed-named container",
                         found == fixed, f"got: {found!r}"))
    results.append(check("find_container makes one appName query with compose type",
                         api.calls == expected_call("compose-forest"),
                         f"calls: {api.calls!r}"))

    api = FakeApi({})
    found = ops.find_container(api, "compose-missing", "demo-home")
    results.append(check("empty response returns None", found is None,
                         f"got: {found!r}"))
    results.append(check("empty response does not query the fixed container name",
                         api.calls == expected_call("compose-missing"),
                         f"calls: {api.calls!r}"))

    api = FakeApi({"compose-missing": [stopped, fixed]})
    found = ops.find_container(api, "compose-missing", "demo-home")
    results.append(check("running container is preferred", found == fixed,
                         f"got: {found!r}"))
    results.append(check("running preference still uses one query",
                         api.calls == expected_call("compose-missing"),
                         f"calls: {api.calls!r}"))

    api = FakeApi({"compose-missing": [stopped]})
    found = ops.find_container(api, "compose-missing", "demo-home")
    results.append(check("stopped container is returned with its state",
                         found == stopped, f"got: {found!r}"))

    api = FakeApi({"compose-forest": [legacy, fixed]})
    listed = ops.list_containers(api, "compose-forest", "demo-home")
    results.append(check("list_containers returns rows beside a fixed-named container",
                         listed == [legacy, fixed], f"got: {listed!r}"))
    results.append(check("list_containers makes one appName query with compose type",
                         api.calls == expected_call("compose-forest"),
                         f"calls: {api.calls!r}"))

    api = FakeApi({"compose-forest": [legacy, legacy]})
    listed = ops.list_containers(api, "compose-forest", "demo-home")
    results.append(check("list_containers deduplicates rows in one response",
                         listed == [legacy], f"got: {listed!r}"))

    api = FakeApi({})
    listed = ops.list_containers(api, "compose-missing", "demo-home")
    results.append(check("list_containers empty response returns no rows after one call",
                         listed == [] and api.calls == expected_call("compose-missing"),
                         f"got: {listed!r}, calls: {api.calls!r}"))
    return results


def create_cases():
    results = []
    original = (hostctl.load_cfg, hostctl.Api, hostctl.resolve_project,
                hostctl.resolve_environment, hostctl.resolve_provider,
                hostctl.compose_names)
    calls = {"post": [], "get": []}
    stored = {}
    stored_name = "openbot-demo-host-a1b2c3"

    class FakeApi:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def post(self, endpoint, payload):
            calls["post"].append((endpoint, dict(payload)))
            if endpoint == "compose.create":
                return {"composeId": "compose-1"}
            if endpoint == "compose.update":
                stored.update(payload)
                return {}
            raise AssertionError(endpoint)

        def get(self, endpoint, **params):
            calls["get"].append((endpoint, params))
            if endpoint == "compose.one":
                record = dict(stored)
                record["appName"] = stored_name
                record["composeStatus"] = "done"
                return record
            raise AssertionError(endpoint)

    hostctl.load_cfg = lambda: {
        "panel_url": "https://panel.invalid",
        "project": "proj",
        "service_name": "openbot",
        "template": {"owner": "o", "repository": "r", "branch": "main",
                     "compose_type": "docker-compose"},
    }
    hostctl.Api = FakeApi
    hostctl.resolve_project = lambda api, name: {"name": "proj"}
    hostctl.resolve_environment = lambda project, name: {"environmentId": "env-1"}
    hostctl.resolve_provider = lambda api, name: {"githubId": "gh-1"}
    hostctl.compose_names = lambda project: []
    args = SimpleNamespace(
        name="Demo Host", slug=None, server_name=None, project=None,
        environment=None, provider=None, owner=None, repository=None,
        branch=None, compose_path="./hosts/demo-host/docker/docker-compose.yml",
        deploy=False, wait=1, json=True)
    try:
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            result = hostctl.cmd_create(args)
        output = captured.getvalue()
        create_payload = next(payload for endpoint, payload in calls["post"]
                              if endpoint == "compose.create")
        update_payload = next(payload for endpoint, payload in calls["post"]
                              if endpoint == "compose.update")
        results.append(check("create sends the openbot-<slug> appName",
                             create_payload.get("appName") == "openbot-demo-host"
                             and create_payload.get("name") == "demo-host",
                             f"got: {create_payload.get('appName')!r}"))
        results.append(check("update does not send appName",
                             "appName" not in update_payload,
                             f"got: {update_payload.get('appName')!r}"))
        results.append(check("create prints the stored appName from compose.one",
                             f"  appName   {stored_name}\n" in output,
                             output))
        results.append(check("create returns the stored appName",
                             result.get("appName") == stored_name,
                             f"got: {result.get('appName')!r}"))
    finally:
        (hostctl.load_cfg, hostctl.Api, hostctl.resolve_project,
         hostctl.resolve_environment, hostctl.resolve_provider,
         hostctl.compose_names) = original
    return results


def delete_cases():
    results = []
    original = (hostctl.load_cfg, hostctl.Api, hostctl.resolve_compose,
                hostctl.ops.list_containers)
    calls = []
    listed = []

    class FakeApi:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def post(self, endpoint, payload):
            calls.append(("post", endpoint, dict(payload)))
            if endpoint == "compose.delete":
                return {}
            raise AssertionError(endpoint)

        def get(self, endpoint, **params):
            calls.append(("get", endpoint, params))
            if endpoint == "compose.one":
                raise hostctl.ApiError(endpoint, 404, "not found")
            raise AssertionError(endpoint)

    def fake_list(api, app_name, name=None):
        listed.append((app_name, name))
        return []

    hostctl.load_cfg = lambda: {"panel_url": "https://panel.invalid"}
    hostctl.Api = FakeApi
    hostctl.resolve_compose = lambda api, cfg, slug, compose_id: {
        "composeId": "compose-1", "appName": "openbot-demo", "name": "demo"}
    hostctl.ops.list_containers = fake_list
    try:
        args = SimpleNamespace(slug="demo", name=None, compose_id=None,
                               delete_volumes=True)
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            removed = hostctl.cmd_delete(args)
        results.append(check("delete removes the app with its volume",
                             removed is True and ("post", "compose.delete",
                             {"composeId": "compose-1", "deleteVolumes": True}) in calls,
                             f"calls: {calls!r}"))
        results.append(check("delete does not run a container command",
                             all(endpoint not in {"schedule.create", "schedule.runManually"}
                                 for _, endpoint, *_ in calls),
                             f"calls: {calls!r}"))
        results.append(check("delete verifies the container lookup by stored appName",
                             listed == [("openbot-demo", "demo")],
                             f"listed: {listed!r}"))

        calls.clear()
        listed.clear()
        args.delete_volumes = False
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            removed = hostctl.cmd_delete(args)
        results.append(check("delete without volumes reports the volume left in place",
                             removed is True and "volumes left in place" in captured.getvalue()
                             and calls[0] == ("post", "compose.delete",
                                              {"composeId": "compose-1", "deleteVolumes": False}),
                             f"calls: {calls!r}, out: {captured.getvalue()!r}"))
    finally:
        (hostctl.load_cfg, hostctl.Api, hostctl.resolve_compose,
         hostctl.ops.list_containers) = original
    return results


def main():
    results = (quoting_cases() + status_cases() + container_lookup_cases()
               + create_cases() + delete_cases())
    failed = [item for item in results if not item]
    print(f"selftest: {len(results) - len(failed)}/{len(results)} case(s) ok")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
