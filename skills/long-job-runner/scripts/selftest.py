#!/usr/bin/env python3
"""Prove the detached runner, its log, step counter and heartbeat.

Starts real detached sample jobs under an isolated shared config tree, watches
their milestones and heartbeats, reads their logs and exit codes back, and
proves the quiet success path stays silent.

    python3 scripts/selftest.py

Exit codes: 0 every case agreed with the promise, 1 at least one did not.
"""

import contextlib
import io
import json
import os
import pathlib
import shutil
import sys
import uuid

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import job  # noqa: E402


def call(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = job.main(argv)
    return code, out.getvalue(), err.getvalue()


def job_id_of(start_output):
    for line in start_output.splitlines():
        if line.startswith("job: "):
            return line.split(": ", 1)[1].strip()
    return ""


def log_of(start_output):
    for line in start_output.splitlines():
        if line.startswith("log: "):
            return line.split(": ", 1)[1].strip()
    return ""


def main():
    cases = []

    def expect(label, condition, detail=""):
        cases.append((label, bool(condition), detail))

    base = config.temp_root()
    tmp = base / f"selftest-{uuid.uuid4().hex[:8]}"
    tmp.mkdir(parents=True, exist_ok=True)
    os.environ["OPENBOT_SKILLS_HOME"] = str(tmp)
    os.environ.pop("OPENBOT_SKILLS_CONFIG", None)
    os.environ.pop("OPENBOT_SKILLS_STATE", None)
    config.save({"heartbeat_seconds": 60})

    sample = tmp / "sample.py"
    sample.write_text(
        "import time\n"
        "print('booting', flush=True)\n"
        "print('STEP 1/3 first milestone', flush=True)\n"
        "time.sleep(0.8)\n"
        "print('STEP 2/3 second milestone', flush=True)\n"
        "time.sleep(0.8)\n"
        "print('STEP 3/3 third milestone', flush=True)\n"
        "print('all done', flush=True)\n",
        encoding="utf-8",
    )

    code, out, err = call(["start", "--name", "sample", "--steps", "3",
                           "--heartbeat", "0.25", "--", sys.executable, str(sample)])
    started = job_id_of(out)
    log_path = log_of(out)
    expect("start detaches and returns a job id, step 0/n and the log path",
           code == 0 and started.startswith("sample-")
           and "step: 0/3" in out and log_path and pathlib.Path(log_path).is_file(),
           out + err)

    code, out, err = call(["watch", started])
    expect("watch prints step k/n with the log path at each milestone",
           code == 0 and "step 1/3 first milestone, log at " + log_path in out
           and "step 2/3 second milestone, log at " + log_path in out
           and "step 3/3 third milestone, log at " + log_path in out, out + err)
    expect("watch prints a heartbeat when silence passes the threshold",
           out.count("heartbeat: no new output for ") >= 2, out)
    expect("watch finishes with the job exit code and a done line",
           "done exit=0, log at " + log_path in out, out)

    log_text = pathlib.Path(log_path).read_text(encoding="utf-8")
    progress = json.loads((config.state_dir() / "jobs" / started / "progress.json").read_text(encoding="utf-8"))
    expect("the detached job writes its full output to the log",
           "booting" in log_text and "all done" in log_text
           and log_text.count("STEP ") == 3, log_text)
    expect("the saved progress records step 3/3, success and exit code 0",
           progress["status"] == "succeeded" and progress["exit_code"] == 0
           and progress["step"] == 3 and progress["total"] == 3, json.dumps(progress))

    code, out, err = call(["status", started])
    expect("status reads the final exit code and log path back from state",
           code == 0 and "done exit=0, log at " + log_path in out, out + err)
    code, out, err = call(["status", started, "--json"])
    restored = json.loads(out) if out.strip().startswith("{") else {}
    expect("status --json returns the saved handle",
           code == 0 and restored.get("exit_code") == 0
           and restored.get("log") == log_path, out + err)

    # A failing job reports its own exit code and leaves a readable log.
    code, out, err = call(["start", "--name", "fail", "--steps", "1",
                           "--heartbeat", "1", "--", sys.executable, "-c",
                           "import sys; print('STEP 1/1 broken', flush=True); sys.exit(4)"])
    failing = job_id_of(out)
    fail_log = log_of(out)
    code, out, err = call(["wait", failing])
    expect("wait exits with the job's failing code and names the log",
           code == 4 and f"job failed exit=4, log at {fail_log}" in err, f"code={code} err={err}")
    fail_progress = json.loads((config.state_dir() / "jobs" / failing / "progress.json").read_text(encoding="utf-8"))
    expect("a failed job is marked failed with its exit code",
           fail_progress["status"] == "failed" and fail_progress["exit_code"] == 4,
           json.dumps(fail_progress))

    # Quiet success: a caller that only needs the result hears nothing.
    code, out, err = call(["start", "--name", "quiet", "--steps", "1",
                           "--heartbeat", "1", "--", sys.executable, "-c",
                           "print('STEP 1/1 ok', flush=True)"])
    quiet = job_id_of(out)
    code, out, err = call(["wait", quiet])
    expect("wait stays silent on success and exits 0",
           code == 0 and out == "" and err == "", f"code={code} out={out!r} err={err!r}")

    code, out, err = call(["start", "--name", "handle", "--steps", "1", "--json",
                           "--", sys.executable, "-c", "print('STEP 1/1 ok', flush=True)"])
    handle = json.loads(out) if out.strip().startswith("{") else {}
    # The worker can finish before start reads the file back, so step and
    # status are whatever the job has reached. The handle itself is one object.
    expect("start --json returns one object the next step can read",
           code == 0 and out.strip().count("\n") == 0
           and handle.get("status") in ("running", "succeeded", "failed")
           and isinstance(handle.get("step"), int)
           and handle.get("total") == 1
           and str(handle.get("id", "")).startswith("handle-")
           and handle.get("log") and pathlib.Path(handle["log"]).is_file()
           and "job:" not in out, out + err)

    code, out, err = call(["status", "missing-job"])
    expect("status refuses an unknown job id", code == 1 and "unknown job" in out, out + err)
    config.config_path().unlink()
    code, out, err = call(["start", "--name", "x", "--steps", "1", "--", sys.executable, "-c", "pass"])
    expect("no config exits 2 with the setup command",
           code == 2 and "scripts/setup.py" in out, out + err)

    shutil.rmtree(tmp, ignore_errors=True)
    if base.is_dir() and not any(base.iterdir()):
        base.rmdir()
        skill_dir = base.parent
        if skill_dir.is_dir() and not any(skill_dir.iterdir()):
            skill_dir.rmdir()
    failed = [case for case in cases if not case[1]]
    for label, ok, detail in cases:
        print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": {detail}"))
    if failed:
        print(f"selftest: {len(failed)} of {len(cases)} case(s) failed")
        return 1
    print(f"selftest: {len(cases)} case(s) ok, detached run, steps, heartbeat, log and exit code checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
