#!/usr/bin/env python3
"""Prove the routine gates decide correctly, on a throwaway fleet.

A gate that only gets tested on the machine it was written on is a guess. This
builds two workspaces and a chat store in a temporary folder, points the skill
config at them, and checks every branch the four gates promise: first pass,
unchanged pass, a changed file, a stale pass, a workspace that follows an older
block, a workspace that disagrees with the others, a workspace that lost its
block markers, and a chat store that changed or disappeared.

    python3 scripts/gates_selftest.py

Exit codes: 0 every case agreed with the promise, 1 at least one did not.
"""

import contextlib
import io
import json
import os
import pathlib
import sqlite3
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import apply_directives  # noqa: E402
import config  # noqa: E402
import directives_gate  # noqa: E402
import fleet  # noqa: E402
import fleet_audit_gate  # noqa: E402
import notes_gate  # noqa: E402
import refresh_directives  # noqa: E402
import transcript_gate  # noqa: E402

SOURCE = "# Test Directives\n\n- One rule every agent shares.\n"


def run(module, argv):
    """Run a gate's main, and return (exit code, last printed line, all lines)."""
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
    directives = root / "directives.md"
    directives.write_text(SOURCE, encoding="utf-8")
    cfg = {"agents_root": str(root / "Agents"),
           "directives_path": str(directives)}
    (root / "Agents").mkdir(parents=True, exist_ok=True)
    config.save(cfg)
    for name in ("A", "B"):
        workspace = root / "Agents" / f"agent-{name.lower()}"
        workspace.mkdir(parents=True)
        code = apply_directives.main([str(workspace), name])
        if code != 0:
            raise RuntimeError(f"apply_directives exited {code} for {name}")
    return cfg, directives


def state(cfg, name):
    return config.state_path(name)


def main():
    cases = []
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="agent-manager-gates-"))
    os.environ["OPENBOT_SKILLS_CONFIG"] = str(tmp / "agent-manager.json")
    cfg, directives = build(tmp)

    workspace_a = tmp / "Agents" / "agent-a"
    workspace_b = tmp / "Agents" / "agent-b"

    def expect(label, condition, detail=""):
        cases.append((label, condition, detail))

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

    # Fleet gate: files, the skill list, and the age limit.
    _, _, lines = run(fleet_audit_gate, [])
    expect("fleet gate wakes once on a new fleet", awake(lines), " ".join(lines[-2:]))
    _, _, lines = run(fleet_audit_gate, [])
    expect("fleet gate sleeps when nothing moved", asleep(lines), " ".join(lines))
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

    # Transcript gate: first pass, unchanged chats, a new message, a missing store.
    chat_db = tmp / "openbot.db"
    db = sqlite3.connect(str(chat_db))
    db.execute("create table projection_thread_messages (thread_id text, created_at text)")
    db.commit()
    cfg["chat_db_path"] = str(chat_db)
    config.save(cfg)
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

    # Directives gate: four shapes, and one write that is not a guess.
    _, _, lines = run(directives_gate, ["--status"])
    expect("directives gate reports in-sync", any(l.startswith("verdict: in-sync")
                                                  for l in lines), " ".join(lines))

    directives.write_text(SOURCE.replace("One rule", "One sharper rule"),
                          encoding="utf-8")
    _, _, lines = run(directives_gate, ["--status"])
    expect("directives gate sees the fleet behind the file",
           any(l.startswith("verdict: all-follow-older") for l in lines),
           " ".join(lines))
    code, _, lines = run(directives_gate, [])
    expect("directives gate wakes on pure propagation", awake(lines), " ".join(lines[-2:]))

    code = refresh_directives.main([])
    expect("refresh applies the owner's newer block", code == 0, f"exit {code}")
    _, _, lines = run(directives_gate, ["--status"])
    expect("directives gate returns to in-sync after the write",
           any(l.startswith("verdict: in-sync") for l in lines), " ".join(lines))

    text = (workspace_b / fleet.AGENTS_NAME).read_text(encoding="utf-8")
    (workspace_b / fleet.AGENTS_NAME).write_text(
        text.replace("One sharper rule", "One local rule"), encoding="utf-8")
    _, _, lines = run(directives_gate, ["--status"])
    expect("directives gate reports a split",
           any(l.startswith("verdict: split") for l in lines), " ".join(lines))

    (workspace_b / fleet.AGENTS_NAME).write_text("# Nothing here\n",
                                                 encoding="utf-8")
    _, _, lines = run(directives_gate, ["--status"])
    expect("directives gate reports a missing block",
           any(l.startswith("verdict: missing-block") for l in lines), " ".join(lines))

    failed = [case for case in cases if not case[1]]
    for label, ok, detail in cases:
        print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": {detail}"))
    if failed:
        print(f"selftest: {len(failed)} of {len(cases)} case(s) failed")
        return 1
    print(f"selftest: {len(cases)} case(s) ok, four gates on one temp fleet")
    return 0


if __name__ == "__main__":
    sys.exit(main())
