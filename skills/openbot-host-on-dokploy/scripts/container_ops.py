"""Operations inside a running host container, over the panel API.

There is no exec endpoint in the docker router: a command runs through a
compose schedule, which Dokploy executes as
``docker exec <container> <shell> -c <command>``. Output cannot be read from the
deployment log without panel file access, so the command redirects its own
output into a file on the container's /data volume and it is read back with
``docker.readContainerFile``.
"""
import base64
import time

OUT_PATH = "/data/hostctl-out.txt"


def find_container(api, app_name):
    containers = api.get("docker.getContainersByAppNameMatch", appName=app_name)
    if not containers:
        return None
    for container in containers:
        if container.get("state") == "running":
            return container
    return containers[0]


def write_file(api, container_id, path, content):
    """docker cp under the hood, so it works on a stopped container too."""
    api.post("docker.writeContainerFile", {
        "containerId": container_id, "path": path, "content": content})


def read_file(api, container_id, path):
    """docker exec cat under the hood, so the container must be running."""
    answer = api.get("docker.readContainerFile", containerId=container_id, path=path)
    return base64.b64decode(answer.get("content", "")).decode("utf-8", "replace")


def file_exists(api, container_id, path):
    try:
        read_file(api, container_id, path)
        return True
    except Exception:
        return False


def delete_file(api, container_id, path):
    """docker exec rm under the hood, so the container must be running.

    Best effort: a missing path is not an error, and a stopped container only
    means the caller has to live with the file.
    """
    try:
        api.post("docker.deleteContainerFile",
                 {"containerId": container_id, "path": path})
        return True
    except Exception:
        return False


def _create_schedule(api, compose_id, service_name, command, name):
    return api.post("schedule.create", {
        "name": name,
        "cronExpression": "0 0 1 1 *",   # never fires; runManually starts it
        "scheduleType": "compose",
        "composeId": compose_id,
        "serviceName": service_name,
        "shellType": "bash",
        "command": command,
        "enabled": False,
    })["scheduleId"]


def exec_sync(api, container_id, compose_id, service_name, command,
              timeout=180, poll=3):
    """Run one command in the container and return what it printed.

    The schedule row is deleted whether the command succeeds or not.
    """
    name = f"hostctl-{int(time.time())}"
    # A stale output file may be root owned from an earlier run, and then the
    # command cannot redirect into it. Remove it before the run starts.
    delete_file(api, container_id, OUT_PATH)
    schedule_id = _create_schedule(api, compose_id, service_name, command, name)
    try:
        api.post("schedule.runManually", {"scheduleId": schedule_id})
        deadline = time.time() + timeout
        while time.time() < deadline:
            if file_exists(api, container_id, OUT_PATH):
                text = read_file(api, container_id, OUT_PATH)
                if "== done ==" in text:
                    return text
            time.sleep(poll)
        raise SystemExit(f"command did not finish within {timeout}s")
    finally:
        api.post("schedule.delete", {"scheduleId": schedule_id})


def run_script(api, container_id, compose_id, service_name, script, args="",
               timeout=180):
    """Write a script into /tmp of the container, run it, return its output."""
    write_file(api, container_id, "/tmp/hostctl-run.sh", script)
    command = (f"bash /tmp/hostctl-run.sh {args} > {OUT_PATH} 2>&1; "
               f"echo '== done ==' >> {OUT_PATH}")
    return exec_sync(api, container_id, compose_id, service_name, command,
                     timeout=timeout)
