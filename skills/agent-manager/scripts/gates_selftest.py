#!/usr/bin/env python3
"""Prove the routine gates and routine health check decide correctly.

A gate that only gets tested on the machine it was written on is a guess. This
builds two workspaces and a chat store in a temporary folder, prepares each
workspace with its role section and notes, points the skill config at them, and
checks every branch the three gates and routine health promise: first pass,
unchanged pass, changed file, changed routine, installed skill, stale pass, and
a chat store that changed or disappeared, plus every routine health flag.

    python3 scripts/gates_selftest.py

Exit codes: 0 every case agreed with the promise, 1 at least one did not.
"""

import contextlib
import datetime
import io
import json
import os
import pathlib
import shutil
import sqlite3
import sys
import time
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import fleet  # noqa: E402
import fleet_audit_gate  # noqa: E402
import notes_gate  # noqa: E402
import routine_health  # noqa: E402
import fleet_window  # noqa: E402
import transcript_gate  # noqa: E402
import workspace  # noqa: E402


def run(module, argv):
    """Run a script's main, and return (exit code, last printed line, all lines)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = module.main(argv)
    lines = [line for line in out.getvalue().splitlines() if line.strip()]
    return code, lines[-1] if lines else "", lines


def awake(lines):
    return lines[-1] == '{"wakeAgent": true}'


def asleep(lines):
    return lines[-1] == '{"wakeAgent": false}'


def build(root):
    cfg = {"agents_root": str(root / "Agents")}
    (root / "Agents").mkdir(parents=True, exist_ok=True)
    config.save(cfg)
    for name in ("A", "B"):
        agent_dir = root / "Agents" / f"agent-{name.lower()}"
        agent_dir.mkdir(parents=True)
        code = workspace.main([str(agent_dir), name])
        if code != 0:
            raise RuntimeError(f"workspace.py exited {code} for {name}")
    return config.load()


def state(cfg, name):
    return config.state_path(name)


def insert_trigger(db, routine_id, schedule, trigger_id=None):
    db.execute(
        "insert into projection_routine_triggers "
        "(trigger_id, routine_id, schedule_json, next_run_at) values (?, ?, ?, ?)",
        (trigger_id or f"trigger-{routine_id}-{time.time_ns()}", routine_id,
         json.dumps(schedule), "2026-12-16T05:00:00.000Z"))


def prove_window_quiet(cases):
    """A quiet finish is an event in the window, not silence and not a user line."""
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("create table projection_threads "
               "(thread_id text, agent_id text, title text)")
    db.execute("create table projection_thread_messages "
               "(message_id text, thread_id text, author text, item_type text, "
               "created_at text, message_json text)")
    db.execute("insert into projection_threads values ('t-duru', 'agent-duru', 'main')")
    db.execute("insert into projection_threads values ('t-vera', 'agent-vera', 'main')")

    def msg(thread, author, item, created, text, source=None):
        body = {"text": text, "itemType": item}
        if source:
            body["source"] = source
        db.execute(
            "insert into projection_thread_messages values (?, ?, ?, ?, ?, ?)",
            (f"m-{thread}-{created}", thread, author, item, created,
             json.dumps(body)),
        )

    msg("t-duru", "user", "routine", "2026-12-16T18:00:00",
        "Check in on your own.", "routine")
    msg("t-duru", "assistant", "routine_quiet_answer", "2026-12-16T18:05:00",
        "Nothing new.")
    msg("t-duru", "system",
        "routine-run-event:succeeded:routine-1:run-1",
        "2026-12-16T18:05:18", "Check-in")
    msg("t-vera", "assistant", "commentary", "2026-12-16T18:01:00",
        "thinking out loud")
    msg("t-vera", "assistant", "final_answer", "2026-12-16T18:02:00", "Done.")
    cfg = {
        "chat_messages_table": "projection_thread_messages",
        "chat_threads_table": "projection_threads",
    }
    names = {"agent-duru": "Duru", "agent-vera": "Vera", "agent-elif": "Elif"}
    data = fleet_window.collect(
        db, cfg, names, "2026-12-16T14:00:00", "2026-12-16T21:00:00", chars=80)
    text = fleet_window.render_text(
        data, "2026-12-16T14:00:00", "2026-12-16T21:00:00")
    kinds = [item["kind"] for item in data["agent-duru"]["items"]]
    cases.append((
        "a quiet finish is kept and is not silence",
        data["agent-duru"]["silent"] is False
        and kinds == ["routine", "quiet", "done"],
        str(kinds),
    ))
    vera_kinds = [item["kind"] for item in data["agent-vera"]["items"]]
    cases.append((
        "commentary stays out of the window",
        vera_kinds == ["agent"] and data["agent-elif"]["silent"] is True,
        str(vera_kinds),
    ))
    silent_tail = text.split("silent", 1)[-1]
    cases.append((
        "the header counts the quiet reply and the done event, and leaves that agent off the silent list",
        "1 user msgs, 0 agent answers, 0 thinking steps, 1 quiet reply, 1 done" in text
        and "[quiet] Nothing new." in text
        and "[done] Check-in" in text
        and "Elif" in silent_tail
        and "Duru" not in silent_tail,
        text,
    ))


def prove_context_reset(cases):
    """A cleared chat is a line in the window, not a missing hour."""
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("create table projection_threads "
               "(thread_id text, agent_id text, title text)")
    db.execute("create table projection_thread_messages "
               "(message_id text, thread_id text, author text, item_type text, "
               "created_at text, message_json text)")
    db.execute("insert into projection_threads values ('t-vera', 'agent-vera', 'main')")

    def msg(author, item, created, text):
        body = {"text": text, "itemType": item}
        db.execute(
            "insert into projection_thread_messages values (?, ?, ?, ?, ?, ?)",
            (f"m-vera-{created}", "t-vera", author, item, created,
             json.dumps(body)),
        )

    msg("user", "", "2026-12-16T17:00:00", "Is the work done?")
    msg("assistant", "commentary", "2026-12-16T17:09:00", "thinking out loud")
    msg("system", "context-reset", "2026-12-16T17:10:00",
        "Context cleared. A new chat starts here.")
    msg("assistant", "final_answer", "2026-12-16T17:12:00", "Yes, it is done.")
    cfg = {
        "chat_messages_table": "projection_thread_messages",
        "chat_threads_table": "projection_threads",
    }
    names = {"agent-vera": "Vera", "agent-elif": "Elif"}
    data = fleet_window.collect(
        db, cfg, names, "2026-12-16T16:40:00", "2026-12-16T18:00:00", chars=80)
    text = fleet_window.render_text(
        data, "2026-12-16T16:40:00", "2026-12-16T18:00:00")
    kinds = [item["kind"] for item in data["agent-vera"]["items"]]
    cases.append((
        "a context reset is kept and commentary stays out",
        kinds == ["user", "reset", "agent"] and data["agent-elif"]["silent"] is True,
        str(kinds),
    ))
    silent_tail = text.split("silent", 1)[-1]
    cases.append((
        "the header counts one context reset and does not call it a user message",
        "1 user msgs, 1 agent answers, 0 thinking steps, 1 context reset" in text
        and "[reset] Context cleared. A new chat starts here." in text
        and "Elif" in silent_tail
        and "Vera" not in silent_tail,
        text,
    ))


def main():
    cases = []
    tmp = config.temp_root() / f"gates-{uuid.uuid4().hex[:8]}"
    tmp.mkdir(parents=True, exist_ok=True)
    os.environ["OPENBOT_SKILLS_HOME"] = str(tmp)
    os.environ.pop("OPENBOT_SKILLS_CONFIG", None)
    os.environ.pop("OPENBOT_SKILLS_STATE", None)
    cfg = build(tmp)

    workspace_a = tmp / "Agents" / "agent-a"
    workspace_b = tmp / "Agents" / "agent-b"

    chat_db = tmp / "openbot.db"
    db = sqlite3.connect(str(chat_db))
    db.execute("create table projection_agents (agent_id text primary key, "
               "thread_id text, agent_json text)")
    db.execute("create table projection_threads (thread_id text primary key, "
               "agent_id text)")
    db.execute("create table projection_thread_messages (thread_id text, "
               "created_at text)")
    db.execute("create table projection_agent_routines (routine_id text primary key, "
               "agent_id text, name text, instruction text, active integer, "
               "timezone text, created_at text, updated_at text, check_script text)")
    db.execute("create table projection_routine_triggers (trigger_id text primary key, "
               "routine_id text, schedule_json text, next_run_at text)")
    db.execute("create table projection_routine_webhooks (routine_id text, "
               "route_id text, event_type text, filters_json text)")
    db.execute("insert into projection_agents values (?, ?, ?)",
               ("agent-a", "thread-a", json.dumps({"name": "A"})))
    db.execute("insert into projection_agents values (?, ?, ?)",
               ("agent-b", "thread-b", json.dumps({"name": "B"})))
    db.commit()
    cfg["chat_db_path"] = str(chat_db)
    config.save(cfg)

    def expect(label, condition, detail=""):
        cases.append((label, condition, detail))

    fresh_rules = (workspace_a / "AGENTS.md").read_text(encoding="utf-8")
    expect("a fresh AGENTS.md names the one editable section and the read-only rest",
           "Only the `# Role Specifics: A` section below belongs to you" in fresh_rules
           and "Every other section of this file is read-only" in fresh_rules, fresh_rules)

    # Notes gate: a first pass wakes, an unchanged pass costs nothing.
    _, _, lines = run(notes_gate, [])
    expect("notes gate wakes once on a new fleet", awake(lines) and
           "first pass" in " ".join(lines), " ".join(lines[-2:]))
    _, _, lines = run(notes_gate, [])
    expect("notes gate sleeps when no note moved", asleep(lines), " ".join(lines))
    (workspace_a / fleet.NOTES_NAME).write_text(
        (workspace_a / fleet.NOTES_NAME).read_text(encoding="utf-8")
        + "\n- A brand new habit.\n", encoding="utf-8")
    _, _, lines = run(notes_gate, [])
    expect("notes gate wakes when a note moves", awake(lines) and
           "changed" in " ".join(lines), " ".join(lines[-2:]))

    # Fleet gate: files, the skill list, routine definitions and the age limit.
    _, _, lines = run(fleet_audit_gate, [])
    expect("fleet gate wakes once on a new fleet", awake(lines), " ".join(lines[-2:]))
    _, _, lines = run(fleet_audit_gate, [])
    expect("fleet gate sleeps when nothing moved", asleep(lines), " ".join(lines))
    db.execute(
        "insert into projection_agent_routines values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("routine-gate", "agent-a", "routine-gate", "Daily quiet check.",
         1, "Europe/Istanbul", "2026-12-01T08:00:00.000Z",
         "2026-12-01T08:00:00.000Z", "gate.sh"))
    insert_trigger(db, "routine-gate", {"kind": "daily", "time": "08:00"})
    db.commit()
    _, _, lines = run(fleet_audit_gate, [])
    expect("fleet gate wakes when a routine changes", awake(lines) and
           "changed" in " ".join(lines), " ".join(lines[-2:]))
    _, _, lines = run(fleet_audit_gate, [])
    expect("fleet gate sleeps again after a routine wake", asleep(lines),
           " ".join(lines))
    skills = workspace_a / ".agents" / "skills" / "an-installed-skill"
    skills.mkdir(parents=True)
    _, _, lines = run(fleet_audit_gate, [])
    expect("fleet gate wakes when a skill is installed", awake(lines),
           " ".join(lines[-2:]))
    stored = json.loads(state(cfg, "fleet-audit-gate.json").read_text(encoding="utf-8"))
    stored["epoch"] = time.time() - 20 * 86400
    state(cfg, "fleet-audit-gate.json").write_text(json.dumps(stored), encoding="utf-8")
    _, _, lines = run(fleet_audit_gate, [])
    expect("fleet gate wakes on a stale pass", awake(lines) and
           "day(s) ago" in " ".join(lines), " ".join(lines[-2:]))
    _, _, lines = run(fleet_audit_gate, ["--max-age", "0"])
    expect("fleet gate stays quiet when the age limit is off", asleep(lines),
           " ".join(lines))

    # Routine health: clean baseline, then one case for each flag.
    db.execute("delete from projection_agent_routines")
    db.execute("delete from projection_routine_triggers")
    db.commit()
    quiet = "Read the spec; when nothing changed call routine_no_update and send no message."
    db.execute(
        "insert into projection_agent_routines values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("r1", "agent-a", "routine-a", quiet, 1, "Europe/Istanbul",
         "2026-12-01T08:00:00.000Z", "2026-12-01T08:00:00.000Z", "a.sh"))
    insert_trigger(db, "r1", {"kind": "daily", "time": "08:00"})
    db.commit()
    code, _, lines = run(routine_health, ["--check"])
    expect("routine health is clean for a healthy routine",
           code == 0 and "0 finding(s)" in " ".join(lines), " ".join(lines))

    insert_trigger(db, "r1", {"kind": "interval", "amount": 15,
                              "unit": "minutes",
                              "anchorAt": "2026-12-15T00:00:00.000Z"})
    db.commit()
    code, _, lines = run(routine_health, ["--check"])
    text = " ".join(lines)
    expect("routine health flags a schedule faster than hourly",
           code == 3 and "too_frequent" in text and "96 times a day" in text,
           text)
    expect("routine health ignores hourly and slower schedules",
           "24 times a day" not in text, text)

    db.execute(
        "insert into projection_agent_routines values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("r2", "agent-b", "routine-b", "Do the work.", 1, "Europe/Istanbul",
         "2026-12-01T08:00:00.000Z", "2026-12-01T08:00:00.000Z", ""))
    insert_trigger(db, "r2", {"kind": "daily", "time": "09:00"})
    db.commit()
    code, _, lines = run(routine_health, ["--check"])
    text = " ".join(lines)
    expect("routine health flags an instruction with no quiet case",
           code == 3 and "no_quiet_case" in text and "B / routine-b" in text,
           text)

    db.executemany(
        "insert into projection_thread_messages values (?, ?)",
        [("thread-a", f"2026-12-15T10:{index // 60:02d}:{index % 60:02d}") for index in range(501)])
    db.commit()
    code, _, lines = run(routine_health, ["--check"])
    text = " ".join(lines)
    expect("routine health flags an active routine on a long chat",
           code == 3 and "long_chat" in text and "501 messages" in text, text)

    second_quiet = quiet + " This one checks a different job."
    db.execute(
        "insert into projection_agent_routines values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("r6", "agent-a", "routine-second", second_quiet, 1, "Europe/Istanbul",
         "2026-12-01T08:00:00.000Z", "2026-12-01T08:00:00.000Z", "b.sh"))
    insert_trigger(db, "r6", {"kind": "daily", "time": "12:00"})
    db.commit()
    code, _, lines = run(routine_health, ["--check"])
    long_lines = [line for line in lines
                  if "[long_chat]" in line and line.startswith("finding: A ")]
    expect("routine health folds one long chat across that agent's routines",
           code == 3 and len(long_lines) == 1
           and "routine-a" in long_lines[0] and "routine-second" in long_lines[0]
           and "2 active routines" in long_lines[0],
           " | ".join(long_lines))

    kept = routine_health.fold_same_flag([
        {"agent_id": "a", "agent": "A", "routine_id": "r1", "routine": "one",
         "flag": "too_frequent", "detail": "every 5 min", "fix": "slow it"},
        {"agent_id": "a", "agent": "A", "routine_id": "r1", "routine": "one",
         "flag": "too_frequent", "detail": "every 10 min", "fix": "slow it"},
        {"agent_id": "a", "agent": "A", "routine_id": "r2", "routine": "two",
         "flag": "too_frequent", "detail": "every 2 min", "fix": "slow it"},
    ])
    second = [item for item in kept if item["detail"] == "every 10 min"]
    expect("a second fast schedule stays its own line when the flag is shared",
           len(kept) == 2 and len(second) == 1 and second[0]["routine_id"] == "r1"
           and any(item["routine_id"] == "" for item in kept),
           str(kept))

    old = (datetime.datetime.now(datetime.timezone.utc)
           - datetime.timedelta(days=60)).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.execute(
        "insert into projection_agent_routines values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("r3", "agent-b", "routine-paused", quiet, 0, "Europe/Istanbul",
         old, old, "paused.sh"))
    insert_trigger(db, "r3", {"kind": "daily", "time": "10:00"})
    db.commit()
    code, _, lines = run(routine_health, ["--check"])
    text = " ".join(lines)
    expect("routine health flags a long-paused routine",
           code == 3 and "paused_long" in text and "paused for 60 days" in text,
           text)

    db.execute(
        "insert into projection_agent_routines values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("r4", "agent-b", "routine-a", quiet, 1, "Europe/Istanbul",
         "2026-12-01T08:00:00.000Z", "2026-12-01T08:00:00.000Z", "a.sh"))
    insert_trigger(db, "r4", {"kind": "daily", "time": "11:00"})
    db.commit()
    code, _, lines = run(routine_health, ["--check"])
    text = " ".join(lines)
    expect("routine health flags duplicate active routines",
           code == 3 and "duplicate" in text and "same name as" in text
           and "same instruction as" in text, text)

    db.execute(
        "insert into projection_agent_routines values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("r5", "agent-b", "routine-no-trigger", quiet, 1, "Europe/Istanbul",
         "2026-12-01T08:00:00.000Z", "2026-12-01T08:00:00.000Z", ""))
    db.commit()
    code, _, lines = run(routine_health, ["--check"])
    text = " ".join(lines)
    expect("routine health flags an active routine with no trigger",
           code == 3 and "no_trigger" in text and "routine-no-trigger" in text,
           text)

    code, _, lines = run(routine_health, ["--json"])
    data = json.loads("\n".join(lines))
    flags = {item["flag"] for item in data["findings"]}
    expect("routine health JSON carries every expected flag",
           code == 0 and {"too_frequent", "long_chat", "no_quiet_case",
                          "paused_long", "duplicate", "no_trigger"} <= flags,
           str(sorted(flags)))
    code, _, lines = run(routine_health, ["--db", str(tmp / "missing.db")])
    expect("routine health exits 2 when the chat store is missing",
           code == 2 and "not found" in " ".join(lines), " ".join(lines))

    # Transcript gate: first pass, unchanged chats, a new message, a missing store.
    _, _, lines = run(transcript_gate, [])
    expect("transcript gate wakes once on a new chat store", awake(lines) and
           "first pass" in " ".join(lines), " ".join(lines[-2:]))
    _, _, lines = run(transcript_gate, [])
    expect("transcript gate sleeps when chats have not moved", asleep(lines),
           " ".join(lines))
    db.execute("insert into projection_thread_messages values ('t1', '2026-12-14T10:00:00')")
    db.commit()
    db.close()
    _, _, lines = run(transcript_gate, [])
    expect("transcript gate wakes on a new chat message", awake(lines) and
           "changed" in " ".join(lines), " ".join(lines[-2:]))
    chat_db.unlink()
    _, _, lines = run(transcript_gate, [])
    expect("transcript gate wakes when the chat store is missing", awake(lines) and
           "not found" in " ".join(lines), " ".join(lines[-2:]))

    recorded_dir = tmp / "recorded-openbot"
    recorded_dir.mkdir(parents=True, exist_ok=True)
    (recorded_dir / "openbot.db").write_bytes(b"")
    record_file = tmp / "host.json"
    record_file.write_text(json.dumps({
        "schema": 3, "host": "demo-host", "os": "linux", "runtime": "native",
        "paths": {"agents_root": str(tmp / "Agents"),
                  "shared_root": str(tmp / "Shared"),
                  "openbot_config": str(recorded_dir)},
    }), encoding="utf-8")
    saved_config_dir = os.environ.pop("OPENBOT_CONFIG_DIR", None)
    try:
        raw = json.loads(config.config_path().read_text(encoding="utf-8"))
        raw["host_record"] = str(record_file)
        raw["chat_db_path"] = str(chat_db)
        config.save(raw)
        loaded = config.load()
        expect("agent-manager reads chat_db_path from the host record",
               loaded["chat_db_path"] == str(recorded_dir / "openbot.db"),
               str(loaded.get("chat_db_path")))
        raw.pop("host_record", None)
        config.save(raw)
        fallback = config.load()
        expect("agent-manager keeps the configured chat path when the record is absent",
               fallback["chat_db_path"] == str(chat_db),
               str(fallback.get("chat_db_path")))
        os.environ["OPENBOT_CONFIG_DIR"] = str(recorded_dir)
        overridden = config.load()
        expect("OPENBOT_CONFIG_DIR overrides the record for one run",
               overridden["chat_db_path"] == str(recorded_dir / "openbot.db"),
               str(overridden.get("chat_db_path")))
    finally:
        if saved_config_dir is not None:
            os.environ["OPENBOT_CONFIG_DIR"] = saved_config_dir

    prove_window_quiet(cases)
    prove_context_reset(cases)

    shutil.rmtree(tmp, ignore_errors=True)
    failed = [case for case in cases if not case[1]]
    for label, ok, detail in cases:
        print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": {detail}"))
    if failed:
        print(f"selftest: {len(failed)} of {len(cases)} case(s) failed")
        return 1
    print(f"selftest: {len(cases)} case(s) ok, three gates and routine health "
          "on one temp fleet")
    return 0


if __name__ == "__main__":
    sys.exit(main())
