#!/usr/bin/env python3
"""Detach a long job, keep its log and step counter, and report progress.

    python3 scripts/job.py start --name build --steps 4 --heartbeat 60 [--json] -- <command>
    python3 scripts/job.py watch <job-id>
    python3 scripts/job.py wait <job-id>
    python3 scripts/job.py status <job-id> [--json]

`start` launches the command in a detached worker and returns at once with the
job id, the log path and the starting step. `--json` prints that same handle
as one object, the shape `status --json` reads back. The command marks each
milestone by
printing a `STEP k/n label` line to stdout; the worker counts it, appends the
output to the job log, and records a heartbeat event whenever no output arrives
for the configured threshold. `watch` prints each milestone as `step k/n, log at
<path>` and each heartbeat; `wait` stays silent on success and exits with the
job's own code. `status` answers from the saved state without waiting.

State lives under `<Shared>/openbot-config/skills/long-job-runner/state/jobs/`.
Exit codes: 0 ok, 1 error or bad usage, 2 setup required, and the job's exit
code for `wait` or `watch` once it finishes.
"""

import argparse
import json
import os
import pathlib
import queue
import re
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402

STEP_LINE = re.compile(r"^\s*STEP\s+(\d+)\s*/\s*(\d+)(?:\s+(.*))?\s*$", re.I)
JOB_ID = re.compile(r"^[a-z0-9][a-z0-9-]{2,80}$")
META = "meta.json"
PROGRESS = "progress.json"
EVENTS = "events.jsonl"
LOG = "log.txt"
POLL_SECONDS = 0.1


def now_text():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_json(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def append_event(job_dir, payload):
    payload = dict(payload)
    payload["at"] = now_text()
    with open(job_dir / EVENTS, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False) + "\n")


def jobs_root():
    return config.state_dir() / "jobs"


def job_dir(job_id):
    if not JOB_ID.match(str(job_id or "")):
        raise ValueError(f"invalid job id {job_id!r}")
    folder = jobs_root() / job_id
    if not (folder / PROGRESS).is_file():
        raise FileNotFoundError(job_id)
    return folder


def read_progress(folder):
    return json.loads((folder / PROGRESS).read_text(encoding="utf-8"))


def require_config():
    try:
        return config.load()
    except config.ConfigMissing as exc:
        print(f"not configured ({exc}); run python3 scripts/setup.py once")
        return None


def heartbeat_value(config_data, override=None):
    raw = override if override is not None else config_data.get("heartbeat_seconds", 60)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"heartbeat threshold {raw!r} is not a number")
    if value <= 0:
        raise ValueError("heartbeat threshold must be greater than zero")
    return value


def slugify(label):
    slug = re.sub(r"[^a-z0-9]+", "-", str(label or "job").lower()).strip("-")
    return (slug or "job")[:28]


def start(argv):
    parser = argparse.ArgumentParser(prog="job.py start")
    parser.add_argument("--name", default="job")
    parser.add_argument("--steps", type=int, required=True)
    parser.add_argument("--heartbeat", type=float, default=None)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 1
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        print("error: start needs a command after --")
        return 1
    if args.steps < 1:
        print("error: --steps must be at least 1")
        return 1
    data = require_config()
    if data is None:
        return 2
    try:
        heartbeat = heartbeat_value(data, args.heartbeat)
    except ValueError as exc:
        print(f"error: {exc}")
        return 1

    job_id = f"{slugify(args.name)}-{time.strftime('%Y%m%d-%H%M%S', time.gmtime())}-{uuid.uuid4().hex[:4]}"
    folder = jobs_root() / job_id
    folder.mkdir(parents=True, exist_ok=False)
    log_path = folder / LOG
    log_path.write_text("", encoding="utf-8")
    created = now_text()
    write_json(folder / META, {
        "id": job_id,
        "name": args.name,
        "steps_total": args.steps,
        "heartbeat_seconds": heartbeat,
        "created_at": created,
        "log": str(log_path),
    })
    write_json(folder / PROGRESS, {
        "id": job_id,
        "name": args.name,
        "status": "running",
        "step": 0,
        "total": args.steps,
        "exit_code": None,
        "heartbeat_seconds": heartbeat,
        "created_at": created,
        "updated_at": created,
        "finished_at": None,
        "log": str(log_path),
    })

    worker_cmd = [sys.executable, str(pathlib.Path(__file__).resolve()), "_worker",
                  str(folder), str(args.steps), str(heartbeat), *command]
    kwargs = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        flags = 0
        for name in ("CREATE_NEW_PROCESS_GROUP", "DETACHED_PROCESS", "CREATE_NO_WINDOW"):
            flags |= getattr(subprocess, name, 0)
        kwargs["creationflags"] = flags
    else:
        kwargs["start_new_session"] = True
    try:
        worker = subprocess.Popen(worker_cmd, **kwargs)
    except OSError as exc:
        write_json(folder / PROGRESS, dict(read_progress(folder), status="failed",
                                           exit_code=1, updated_at=now_text(),
                                           finished_at=now_text()))
        print(f"error: could not start the worker: {exc}")
        return 1
    meta = json.loads((folder / META).read_text(encoding="utf-8"))
    meta["worker_pid"] = worker.pid
    write_json(folder / META, meta)

    if args.json:
        print(json.dumps(read_progress(folder), ensure_ascii=False))
    else:
        print(f"job: {job_id}")
        print(f"step: 0/{args.steps}")
        print(f"log: {log_path}")
    return 0


def worker(argv):
    folder = pathlib.Path(argv[0])
    steps = int(argv[1])
    heartbeat = float(argv[2])
    command = list(argv[3:])
    progress_path = folder / PROGRESS
    progress = json.loads(progress_path.read_text(encoding="utf-8"))
    log_path = pathlib.Path(progress["log"])

    def save_progress():
        progress["updated_at"] = now_text()
        write_json(progress_path, progress)

    def emit(kind, **fields):
        payload = {"type": kind, "step": progress["step"], "total": progress["total"]}
        payload.update(fields)
        append_event(folder, payload)

    append_event(folder, {"type": "started", "step": 0, "total": steps})
    try:
        proc = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
    except OSError as exc:
        with open(log_path, "a", encoding="utf-8") as handle:
            handle.write(f"could not start command: {exc}\n")
        progress.update(status="failed", exit_code=127, finished_at=now_text())
        save_progress()
        emit("done", status="failed", exit_code=127)
        return 0

    lines = queue.Queue()

    def reader():
        try:
            for line in proc.stdout:
                lines.put(line)
        finally:
            lines.put(None)

    threading.Thread(target=reader, daemon=True).start()
    last_output = time.monotonic()
    code = 1
    try:
        with open(log_path, "a", encoding="utf-8") as log:
            while True:
                wait = max(0.01, heartbeat - (time.monotonic() - last_output))
                try:
                    item = lines.get(timeout=wait)
                except queue.Empty:
                    if proc.poll() is None:
                        emit("heartbeat", idle_seconds=round(time.monotonic() - last_output, 2))
                        last_output = time.monotonic()
                    continue
                if item is None:
                    break
                log.write(item)
                log.flush()
                last_output = time.monotonic()
                match = STEP_LINE.match(item)
                if match:
                    step = int(match.group(1))
                    total = int(match.group(2))
                    progress["step"] = step
                    progress["total"] = total
                    save_progress()
                    emit("step", step=step, total=total, label=(match.group(3) or "").strip())
        code = proc.wait()
    finally:
        if proc.poll() is None:
            proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    progress["status"] = "succeeded" if code == 0 else "failed"
    progress["exit_code"] = code
    progress["finished_at"] = now_text()
    save_progress()
    emit("done", status=progress["status"], exit_code=code)
    return 0


def _open_job(job_id):
    data = require_config()
    if data is None:
        return None, 2
    try:
        return job_dir(job_id), 0
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: unknown job {exc}")
        return None, 1


def _event_loop(job_id, quiet, wait_only):
    folder, code = _open_job(job_id)
    if folder is None:
        return code
    events_path = folder / EVENTS
    seen = 0
    while True:
        progress = read_progress(folder)
        log = progress["log"]
        if events_path.is_file():
            raw_lines = events_path.read_text(encoding="utf-8").splitlines()
            for line in raw_lines[seen:]:
                seen += 1
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                kind = event.get("type")
                if not quiet and not wait_only:
                    if kind == "step":
                        suffix = f" {event['label']}" if event.get("label") else ""
                        print(f"step {event['step']}/{event['total']}{suffix}, log at {log}", flush=True)
                    elif kind == "heartbeat":
                        print(f"heartbeat: no new output for {event.get('idle_seconds')}s, "
                              f"step {event['step']}/{event['total']}, log at {log}", flush=True)
                    elif kind == "done":
                        print(f"done exit={event.get('exit_code')}, log at {log}", flush=True)
                if kind == "done":
                    exit_code = event.get("exit_code")
                    if wait_only and exit_code:
                        print(f"job failed exit={exit_code}, log at {log}", file=sys.stderr)
                    return exit_code if isinstance(exit_code, int) else 1
        if progress.get("status") != "running" and progress.get("exit_code") is not None:
            exit_code = progress["exit_code"]
            if wait_only and exit_code:
                print(f"job failed exit={exit_code}, log at {progress['log']}", file=sys.stderr)
            return exit_code if isinstance(exit_code, int) else 1
        time.sleep(POLL_SECONDS)


def watch(argv):
    parser = argparse.ArgumentParser(prog="job.py watch")
    parser.add_argument("job_id")
    parser.add_argument("--quiet", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 1
    return _event_loop(args.job_id, args.quiet, False)


def wait(argv):
    parser = argparse.ArgumentParser(prog="job.py wait")
    parser.add_argument("job_id")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 1
    return _event_loop(args.job_id, True, True)


def status(argv):
    parser = argparse.ArgumentParser(prog="job.py status")
    parser.add_argument("job_id")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 1
    folder, code = _open_job(args.job_id)
    if folder is None:
        return code
    progress = read_progress(folder)
    if args.json:
        print(json.dumps(progress, ensure_ascii=False))
    elif progress.get("status") == "running":
        print(f"running step {progress['step']}/{progress['total']}, log at {progress['log']}")
    else:
        print(f"done exit={progress.get('exit_code')}, log at {progress['log']}")
    return 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    action, rest = argv[0], argv[1:]
    if action == "start":
        return start(rest)
    if action == "watch":
        return watch(rest)
    if action == "wait":
        return wait(rest)
    if action == "status":
        return status(rest)
    if action == "_worker":
        return worker(rest)
    print(f"error: unknown action {action!r}; use start, watch, wait or status")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
