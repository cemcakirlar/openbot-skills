#!/usr/bin/env python3
"""Prove the standing-directives and OpenBot checks on a throwaway host.

Builds two workspaces, a directives file and a chat store in a temporary folder,
then checks every shape the skill promises: insert into fresh workspaces,
propagate one older block, refuse a split or broken fleet, gate wake and sleep,
and the chat-store check in all three outcomes.

    python3 scripts/selftest.py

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

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import directives  # noqa: E402
import directives_gate  # noqa: E402
import probe  # noqa: E402

SOURCE = "# Test Directives\n\n- One rule every agent shares.\n"


def run(module, argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = module.main(argv)
    lines = [line for line in out.getvalue().splitlines() if line.strip()]
    return code, lines


def awake(lines):
    return bool(lines) and lines[-1] == '{"wakeAgent": true}'


def asleep(lines):
    return bool(lines) and lines[-1] == '{"wakeAgent": false}'


def main():
    cases = []

    def expect(label, condition, detail=""):
        cases.append((label, bool(condition), detail))

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="host-manager-selftest-"))
    os.environ["OPENBOT_SKILLS_CONFIG"] = str(tmp / "host-manager.json")
    os.environ["OPENBOT_SKILLS_STATE"] = str(tmp / "state")
    directives_file = tmp / "directives.md"
    directives_file.write_text(SOURCE, encoding="utf-8")
    data = json.loads(json.dumps(config.DEFAULTS))
    data["paths"] = {"agents_root": str(tmp / "Agents"),
                     "shared_root": str(tmp / "Shared")}
    data["directives_path"] = str(directives_file)
    data["chat_db_path"] = str(tmp / "openbot.db")
    config.save(data)
    cfg = config.load()
    paths = config.resolve_paths(cfg)
    workspace_a = tmp / "Agents" / "agent-aaa"
    workspace_b = tmp / "Agents" / "agent-bbb"
    for workspace, name in ((workspace_a, "A"), (workspace_b, "B")):
        workspace.mkdir(parents=True)
        (workspace / "AGENTS.md").write_text(f"# Role Specifics: {name}\n", encoding="utf-8")

    item = {"id": "directives.workspaces", "lane": "owner", "fix": "fix by hand"}

    result = directives.survey(cfg, paths)
    expect("fresh workspaces need the block", result["shape"] == "needs-block",
           result["detail"])
    line = probe.directives_check(item, cfg, paths)
    expect("verify marks needs-block as host lane",
           line.status == "behind" and line.lane == "host", str(line))

    changed = directives.apply_workspaces(cfg, paths)
    expect("apply inserts into both workspaces", len(changed) == 2, "\n".join(changed))
    text_a = (workspace_a / "AGENTS.md").read_text(encoding="utf-8")
    expect("inserted file keeps header, block and role",
           text_a.startswith("# Standing Directives (A)\n\n")
           and "# Test Directives" in text_a
           and text_a.rstrip().endswith("# Role Specifics: A"),
           text_a)
    result = directives.survey(cfg, paths)
    expect("fleet is in-sync after insert", result["shape"] == "in-sync", result["detail"])
    line = probe.directives_check(item, cfg, paths)
    expect("verify marks in-sync ok", line.status == "ok", str(line))

    directives_file.write_text(SOURCE.replace("One rule", "One sharper rule"),
                               encoding="utf-8")
    result = directives.survey(cfg, paths)
    expect("changed file makes the fleet follow an older block",
           result["shape"] == "all-follow-older", result["detail"])
    line = probe.directives_check(item, cfg, paths)
    expect("older block is host lane drift", line.status == "behind" and line.lane == "host",
           str(line))
    changed = directives.apply_workspaces(cfg, paths)
    expect("apply propagates the newer block", len(changed) == 2, "\n".join(changed))
    result = directives.survey(cfg, paths)
    expect("fleet returns to in-sync after propagation", result["shape"] == "in-sync",
           result["detail"])

    text_b = (workspace_b / "AGENTS.md").read_text(encoding="utf-8")
    (workspace_b / "AGENTS.md").write_text(
        text_b.replace("One sharper rule", "One local rule"), encoding="utf-8")
    result = directives.survey(cfg, paths)
    expect("a hand edit shows as a split", result["shape"] == "split", result["detail"])
    before = (workspace_b / "AGENTS.md").read_text(encoding="utf-8")
    changed = directives.apply_workspaces(cfg, paths)
    expect("apply refuses to guess on a split", not changed
           and (workspace_b / "AGENTS.md").read_text(encoding="utf-8") == before,
           result["detail"])
    line = probe.directives_check(item, cfg, paths)
    expect("split stays owner lane", line.lane == "owner", str(line))

    (workspace_b / "AGENTS.md").write_text("# Nothing here\n", encoding="utf-8")
    result = directives.survey(cfg, paths)
    expect("a lost role section shows as broken", result["shape"] == "broken",
           result["detail"])
    changed = directives.apply_workspaces(cfg, paths)
    expect("apply writes nothing on a broken workspace", not changed, result["detail"])

    (workspace_b / "AGENTS.md").write_text("# Role Specifics: B\n", encoding="utf-8")
    changed = directives.apply_workspaces(cfg, paths)
    expect("a fresh workspace is filled from the source again", len(changed) == 1,
           "\n".join(changed))
    result = directives.survey(cfg, paths)
    expect("fleet is in-sync again", result["shape"] == "in-sync", result["detail"])

    _, lines = run(directives_gate, ["--status"])
    expect("gate status prints the verdict",
           any(line.startswith("verdict: in-sync") for line in lines), "\n".join(lines))
    _, lines = run(directives_gate, [])
    expect("gate wakes once on a new fleet state", awake(lines), "\n".join(lines[-2:]))
    _, lines = run(directives_gate, [])
    expect("gate sleeps when the fleet is unchanged", asleep(lines), "\n".join(lines[-2:]))
    directives_file.write_text(SOURCE.replace("One sharper rule", "One calmer rule"),
                               encoding="utf-8")
    _, lines = run(directives_gate, [])
    expect("gate wakes when it must propagate", awake(lines)
           and "all-follow-older" in " ".join(lines), "\n".join(lines[-2:]))
    directives.apply_workspaces(cfg, paths)
    _, lines = run(directives_gate, [])
    expect("gate sleeps once the propagated fleet is in-sync", asleep(lines),
           "\n".join(lines[-2:]))
    directives_file.write_text(SOURCE.replace("One sharper rule", "One calmer rule")
                               .replace("One rule", "One calmer rule"), encoding="utf-8")
    directives.apply_workspaces(cfg, paths)
    _, lines = run(directives_gate, [])
    expect("gate notices a new source hash", awake(lines) and "changed" in " ".join(lines),
           "\n".join(lines[-2:]))
    _, lines = run(directives_gate, [])
    expect("gate sleeps after the new source is recorded", asleep(lines),
           "\n".join(lines[-2:]))

    store_item = {"id": "openbot.chat_store", "kind": "chat_store", "lane": "owner",
                  "fix": "start OpenBot once"}
    line = probe.openbot(store_item, cfg)
    expect("missing chat store is reported", line.status == "missing", str(line))
    db = sqlite3.connect(cfg["chat_db_path"])
    db.execute("create table projection_thread_messages (thread_id text, created_at text)")
    db.commit()
    db.close()
    line = probe.openbot(store_item, cfg)
    expect("chat store without the expected tables is drift",
           line.status == "drift" and "missing table" in line.detail, str(line))
    db = sqlite3.connect(cfg["chat_db_path"])
    db.execute("create table projection_agents (id text)")
    db.execute("create table projection_threads (id text)")
    db.execute("insert into projection_thread_messages values ('t1', '2026-12-14T10:00:00')")
    db.commit()
    db.close()
    line = probe.openbot(store_item, cfg)
    expect("complete chat store is ok", line.status == "ok" and "1 messages" in line.detail,
           str(line))

    failed = [case for case in cases if not case[1]]
    for label, ok, detail in cases:
        print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": {detail}"))
    if failed:
        print(f"selftest: {len(failed)} of {len(cases)} case(s) failed")
        return 1
    print(f"selftest: {len(cases)} case(s) ok, directives and OpenBot checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
