"""Operations inside a running host container, over the panel API.

There is no exec endpoint in the docker router: a command runs through a
compose schedule, which Dokploy executes inside the container. Output cannot be
read from the deployment log without panel file access, so the command writes
its own output into the configured work folder on the container volume and the
caller reads it back with ``docker.readContainerFile``.
"""
import base64
import posixpath
import shlex
import time


def helper_paths(work_dir):
    """Names of the three helper files inside the host container work folder."""
    root = str(work_dir).rstrip("/") or "/"
    return {
        "run": posixpath.join(root, "hostctl-run.sh"),
        "out": posixpath.join(root, "hostctl-out.txt"),
        "claim": posixpath.join(root, "hostctl-claim.txt"),
    }


def container_names(app_name, name=None):
    """Names the panel may know one compose app's container by.

    Docker Compose names an unnamed container from Dokploy's generated appName,
    while the rendered host template sets container_name to openbot-<host>.
    """
    names = []
    if app_name:
        names.append(app_name)
    if name:
        fixed = f"openbot-{name}"
        if fixed not in names:
            names.append(fixed)
    return names


def list_containers(api, app_name, name=None):
    """Every container the panel reports for either candidate name, deduplicated."""
    found = []
    seen = set()
    for wanted in container_names(app_name, name):
        containers = api.get("docker.getContainersByAppNameMatch", appName=wanted) or []
        for container in containers:
            key = container.get("containerId") or container.get("name")
            if key is not None and key in seen:
                continue
            if key is not None:
                seen.add(key)
            found.append(container)
    return found


def find_container(api, app_name, name=None):
    """Find the app's container under the generated appName, then the fixed name."""
    for wanted in container_names(app_name, name):
        containers = api.get("docker.getContainersByAppNameMatch", appName=wanted) or []
        if not containers:
            continue
        for container in containers:
            if container.get("state") == "running":
                return container
        return containers[0]
    return None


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


def exec_sync(api, container_id, compose_id, service_name, command, out_path,
              timeout=180, poll=3):
    """Run one command in the container and return what it printed.

    The schedule row is deleted whether the command succeeds or not.
    """
    name = f"hostctl-{int(time.time())}"
    # A stale output file may be root owned from an earlier run, and then the
    # command cannot overwrite it. Remove it before the run starts.
    delete_file(api, container_id, out_path)
    schedule_id = _create_schedule(api, compose_id, service_name, command, name)
    try:
        api.post("schedule.runManually", {"scheduleId": schedule_id})
        deadline = time.time() + timeout
        while time.time() < deadline:
            if file_exists(api, container_id, out_path):
                text = read_file(api, container_id, out_path)
                if "== done ==" in text:
                    return text
            time.sleep(poll)
        raise SystemExit(f"command did not finish within {timeout}s")
    finally:
        api.post("schedule.delete", {"scheduleId": schedule_id})


def run_script(api, container_id, compose_id, service_name, script, work_dir,
               args=(), timeout=180):
    """Write a script into the container work folder, run it, return its output.

    ``args`` is a sequence of argument values, never a shell fragment. Each
    value is quoted here so a space, quote or dollar sign in a name or path
    cannot change the command.
    """
    if isinstance(args, (str, bytes)):
        raise TypeError("args must be a sequence of argument values, not a shell string")
    paths = helper_paths(work_dir)
    write_file(api, container_id, paths["run"], script)
    parts = [shlex.quote(paths["run"])] + [shlex.quote(str(value)) for value in args]
    command = (f"bash {' '.join(parts)} > {shlex.quote(paths['out'])} 2>&1; "
               f"echo '== done ==' >> {shlex.quote(paths['out'])}")
    return exec_sync(api, container_id, compose_id, service_name, command,
                     out_path=paths["out"], timeout=timeout)
