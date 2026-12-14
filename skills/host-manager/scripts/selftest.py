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
import shutil
import sqlite3
import sys
import uuid

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import dashboard  # noqa: E402
import dashboard_gate  # noqa: E402
import directives  # noqa: E402
import directives_gate  # noqa: E402
import journal  # noqa: E402
import probe  # noqa: E402
import setup as setup_script  # noqa: E402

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

    tmp = config.temp_root() / f"selftest-{uuid.uuid4().hex[:8]}"
    tmp.mkdir(parents=True, exist_ok=True)
    os.environ["OPENBOT_SKILLS_HOME"] = str(tmp)
    os.environ.pop("OPENBOT_SKILLS_CONFIG", None)
    os.environ.pop("OPENBOT_SKILLS_STATE", None)
    openbot_store = tmp / "OpenBot"
    openbot_store.mkdir(parents=True, exist_ok=True)
    os.environ["OPENBOT_CONFIG_DIR"] = str(openbot_store)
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

    sample_names = setup_script.samples()
    expect("shipped directives sample is listed", "household" in sample_names,
           str(sample_names))
    if "household" in sample_names:
        sample_target = tmp / "sample-directives.md"
        copied, created = setup_script.copy_sample(sample_target, "household")
        sample_block, _ = directives.block_text({"directives_path": str(copied)})
        expect("copying a sample writes a valid directives block",
               created and sample_block is not None, str(copied))

    missing_cfg = dict(cfg, directives_path=str(tmp / "missing-directives.md"))
    missing_result = directives.survey(missing_cfg, paths)
    missing_line = probe.directives_check(item, missing_cfg, paths)
    expect("missing directives asks for empty or a sample",
           missing_result["shape"] == "no-source"
           and "--directives empty" in missing_line.fix
           and "--directives sample:" in missing_line.fix,
           str(missing_line))
    empty_file = tmp / "empty-directives.md"
    empty_file.write_text("# First section\n\n<!-- no rules yet -->\n", encoding="utf-8")
    empty_cfg = dict(cfg, directives_path=str(empty_file))
    empty_result = directives.survey(empty_cfg, paths)
    empty_line = probe.directives_check(item, empty_cfg, paths)
    expect("empty scaffold is distinguished from a missing file",
           "empty directives scaffold" in empty_result["detail"]
           and "--directives sample:" in empty_line.fix, str(empty_line))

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

    # Dashboard template, generator, verify content check and refresh gate.
    card_store = openbot_store / "openbot-dashboard-v1.json"
    page_store = openbot_store / "openbot-dashboard-pages-v1.json"
    item = {"id": "dashboard.content", "kind": "content", "lane": "owner",
            "fix": "run the dashboard generator"}

    empty = dashboard.render_all([], cfg)
    expect("dashboard all names the exact declared titles",
           empty["titles"] == dashboard.TITLES, str(empty.get("titles")))
    expect("empty history page has an empty-result fingerprint",
           dashboard.marker_fingerprint(empty["page"])
           == dashboard.result_fingerprint(None), empty["page"][-80:])

    first_payload = {
        "status": "drift", "exit": 3,
        "declared_version": 6, "accepted_version": 6,
        "counts": {"ok": 16, "drift": 1, "unexpected": 0},
        "declared": [
            {"id": "tool.python3", "status": "ok", "detail": "3.12.3",
             "lane": "owner", "fix": ""},
            {"id": "openbot.chat_store", "status": "ok",
             "detail": "10275 messages at ~/.config/OpenBot/openbot.db",
             "lane": "owner", "fix": ""},
            {"id": "history.verify", "status": "ok",
             "detail": "35 records, last 0.0h ago (exit 3)",
             "lane": "owner", "fix": ""},
        ],
        "drift": [{"id": "dashboard.content", "status": "drift",
                   "detail": "page stale", "lane": "owner",
                   "fix": "run generator"}],
        "unexpected": [],
    }
    journal.append(first_payload, host="test-host",
                   recorded_at="2026-12-14T19:08:35Z")
    entries = journal.read()
    card = dashboard.drift_card(entries, cfg)
    expect("drift card shows the last drift count",
           card["number"] == "1", str(card))
    expect("drift caption formats local time with the configured timezone",
           "14 Ara 2026 22:08" in card["caption"]
           and "(Europe/Istanbul)" in card["caption"]
           and "16 temiz" in card["caption"], card["caption"])
    utc_cfg = dict(cfg, dashboard_timezone="UTC")
    utc_card = dashboard.drift_card(entries, utc_cfg)
    expect("drift caption follows a configured timezone",
           "14 Ara 2026 19:08" in utc_card["caption"]
           and "(UTC)" in utc_card["caption"], utc_card["caption"])
    runs = dashboard.runs_chart(entries, cfg)
    expect("runs chart is a bar block of the last drift counts",
           runs.splitlines()[:3] == ["type: bar",
                                     "title: Host verify · son 12 koşu farkı",
                                     "run,drift"]
           and runs.splitlines()[-1] == "14.12 22:08:35,1", runs)
    page = dashboard.page_markdown(entries, cfg)
    expect("page has summary, stats, drift table, clean summary and recent runs",
           "1 açık fark" in page
           and "1 | Açık fark | son doğrulama | bad" in page
           and "| `dashboard.content` | drift | owner | run generator |" in page
           and "**3 kontrol temiz:** `tool.python3`, `openbot.chat_store`, "
               "`history.verify`" in page
           and "| 14 Ara 2026 22:08 | 3 | 16 | 1 | 0 |" in page
           and dashboard.marker_fingerprint(page)
           == dashboard.result_fingerprint(entries[-1]), page)
    combined = dashboard.render_all(entries, cfg)
    expect("dashboard all matches the individual outputs",
           combined["drift"] == card and combined["runs"] == runs
           and combined["page"] == page, str(list(combined)))
    expect("v1 page validates cleanly",
           dashboard.validate_page(page, entries[-1], cfg) == [],
           str(dashboard.validate_page(page, entries[-1], cfg)))
    expect("page without stats block fails the template check",
           any("stats block" in problem for problem in dashboard.validate_page(
               page.replace("```stats", "```text"), entries[-1], cfg)))
    stale = page.replace(dashboard.marker_line(dashboard.result_fingerprint(entries[-1])),
                         dashboard.marker_line("0" * 16))
    expect("page with an older marker is stale",
           any("stale" in problem for problem in dashboard.validate_page(
               stale, entries[-1], cfg)))

    def write_surfaces(card_entries, page_entries):
        cards = []
        for index, (mode, title, body) in enumerate((
                ("drift", dashboard.TITLES["drift"],
                 dashboard.drift_body(card_entries, cfg)),
                ("runs", dashboard.TITLES["runs"],
                 {"kind": "chart",
                  "source": dashboard.runs_chart(card_entries, cfg)}))):
            cards.append({
                "id": f"c{index + 1}", "agentId": "agent-test",
                "title": title, "body": body, "cols": 1, "rows": 2,
                "request": "test",
                "refresh": {
                    "command": "python3 .agents/skills/host-manager/scripts/dashboard.py "
                               + mode,
                    "everySeconds": 600,
                },
                "updatedAt": "2026-12-14T19:09:00.000Z",
            })
        card_store.write_text(json.dumps({
            "version": 2, "revision": 1, "cards": cards,
        }), encoding="utf-8")
        page_store.write_text(json.dumps({
            "version": 1, "revision": 1,
            "pages": [{
                "id": "p1", "agentId": "agent-test",
                "title": dashboard.TITLES["page"],
                "markdown": dashboard.page_markdown(page_entries, cfg),
                "updatedAt": "2026-12-14T19:09:00.000Z",
            }],
            "pendingDeletes": [],
        }), encoding="utf-8")

    write_surfaces(entries, entries)
    line = probe.dashboard_content(item, cfg)
    expect("verify marks templated cards and a current page ok",
           line.status == "ok"
           and dashboard.result_fingerprint(entries[-1]) in line.detail, str(line))

    original_cards = json.loads(card_store.read_text(encoding="utf-8"))
    original_pages = json.loads(page_store.read_text(encoding="utf-8"))
    changed = json.loads(json.dumps(original_cards))
    changed["cards"][0]["body"]["caption"] = "last run yesterday"
    card_store.write_text(json.dumps(changed), encoding="utf-8")
    line = probe.dashboard_content(item, cfg)
    expect("card body outside the template is drift",
           line.status == "drift" and "body does not match" in line.detail, str(line))
    changed = json.loads(json.dumps(original_cards))
    changed["cards"][0]["refresh"]["command"] = "python3 old_script.py"
    card_store.write_text(json.dumps(changed), encoding="utf-8")
    line = probe.dashboard_content(item, cfg)
    expect("card refresh not pointing at the generator is drift",
           line.status == "drift" and "refresh command" in line.detail, str(line))
    card_store.write_text(json.dumps(original_cards), encoding="utf-8")

    changed = json.loads(json.dumps(original_pages))
    changed["pages"][0]["markdown"] = stale
    page_store.write_text(json.dumps(changed), encoding="utf-8")
    line = probe.dashboard_content(item, cfg)
    expect("stale page is drift",
           line.status == "drift" and "stale" in line.detail, str(line))
    changed = json.loads(json.dumps(original_pages))
    changed["pages"][0]["markdown"] = page.replace("```stats", "```text")
    page_store.write_text(json.dumps(changed), encoding="utf-8")
    line = probe.dashboard_content(item, cfg)
    expect("page outside the template is drift",
           line.status == "drift" and "stats block" in line.detail, str(line))
    changed = json.loads(json.dumps(original_pages))
    changed["pages"][0]["title"] = "Renamed page"
    page_store.write_text(json.dumps(changed), encoding="utf-8")
    line = probe.dashboard_content(item, cfg)
    expect("renamed page is reported by the content check",
           line.status == "drift" and "no page titled" in line.detail, str(line))
    page_store.write_text(json.dumps(original_pages), encoding="utf-8")

    _, lines = run(dashboard_gate, ["--status"])
    expect("dashboard gate status names a current page",
           any(line.startswith("verdict:") and "current" in line for line in lines),
           "\n".join(lines))
    _, lines = run(dashboard_gate, [])
    expect("dashboard gate sleeps when the page matches the last result",
           asleep(lines), "\n".join(lines[-2:]))
    expect("dashboard gate stores the fingerprint",
           json.loads(dashboard_gate.state_path().read_text(encoding="utf-8"))
           ["fingerprint"] == dashboard.result_fingerprint(entries[-1]),
           dashboard_gate.state_path().read_text(encoding="utf-8"))
    changed = json.loads(json.dumps(original_pages))
    changed["pages"][0]["markdown"] = stale
    page_store.write_text(json.dumps(changed), encoding="utf-8")
    _, lines = run(dashboard_gate, [])
    expect("dashboard gate wakes on a stale page",
           awake(lines) and "stale" in " ".join(lines), "\n".join(lines[-2:]))
    page_store.write_text(json.dumps(original_pages), encoding="utf-8")

    second_payload = json.loads(json.dumps(first_payload))
    second_payload["status"] = "ok"
    second_payload["exit"] = 0
    second_payload["counts"] = {"ok": 17, "drift": 0, "unexpected": 0}
    second_payload["drift"] = []
    second_payload["declared"].append({
        "id": "dashboard.content", "status": "ok", "detail": "page current",
        "lane": "owner", "fix": "",
    })
    journal.append(second_payload, host="test-host",
                   recorded_at="2026-12-14T19:10:35Z")
    entries2 = journal.read()
    _, lines = run(dashboard_gate, [])
    expect("dashboard gate wakes when a new verify result differs from the page",
           awake(lines) and "stale" in " ".join(lines), "\n".join(lines[-2:]))
    write_surfaces(entries2, entries2)
    _, lines = run(dashboard_gate, [])
    expect("dashboard gate sleeps after the page matches the new result",
           asleep(lines), "\n".join(lines[-2:]))

    fresh_payload = json.loads(json.dumps(second_payload))
    fresh_payload["counts"] = {"ok": 17, "drift": 0, "unexpected": 0}
    fresh_payload["exit"] = 0
    for row in fresh_payload["declared"]:
        if row["id"] == "openbot.chat_store":
            row["detail"] = "10276 messages at ~/.config/OpenBot/openbot.db"
        elif row["id"] == "history.verify":
            row["detail"] = "36 records, last 0.0h ago (exit 0)"
    expect("fingerprint ignores recorded time and volatile check details",
           dashboard.result_fingerprint(fresh_payload)
           == dashboard.result_fingerprint(second_payload),
           dashboard.result_fingerprint(fresh_payload))
    verdict_changed = json.loads(json.dumps(fresh_payload))
    verdict_changed["declared"][0]["status"] = "drift"
    expect("fingerprint changes when a check status changes",
           dashboard.result_fingerprint(verdict_changed)
           != dashboard.result_fingerprint(fresh_payload),
           dashboard.result_fingerprint(verdict_changed))
    fix_changed = json.loads(json.dumps(fresh_payload))
    fix_changed["declared"][0]["fix"] = "install Python 3.12"
    expect("fingerprint changes when a row fix changes",
           dashboard.result_fingerprint(fix_changed)
           != dashboard.result_fingerprint(fresh_payload),
           dashboard.result_fingerprint(fix_changed))
    journal.append(fresh_payload, host="test-host",
                   recorded_at=journal.now())
    entries3 = journal.read()
    line = probe.dashboard_content(item, cfg)
    expect("page stays current across a repeated clean result with new detail text",
           line.status == "ok", str(line))
    _, lines = run(dashboard_gate, [])
    expect("dashboard gate sleeps when only volatile detail text changed",
           asleep(lines), "\n".join(lines[-2:]))
    write_surfaces(entries3[:-1], entries3)
    line = probe.dashboard_content(item, cfg)
    expect("card still showing the previous result is tolerated inside its refresh window",
           line.status == "ok", str(line))
    old_payload = json.loads(json.dumps(fresh_payload))
    old_payload["counts"] = {"ok": 16, "drift": 1, "unexpected": 0}
    old_payload["drift"] = first_payload["drift"]
    history_path = journal.path()
    lines_on_disk = history_path.read_text(encoding="utf-8").splitlines()
    lines_on_disk[-1] = json.dumps(journal.record(old_payload, host="test-host",
                                                   recorded_at="2020-01-01T00:00:00Z"))
    history_path.write_text("\n".join(lines_on_disk) + "\n", encoding="utf-8")
    entries_old = journal.read()
    write_surfaces(entries_old[:-1], entries_old)
    line = probe.dashboard_content(item, cfg)
    expect("card behind its refresh window is drift",
           line.status == "drift" and "body does not match" in line.detail, str(line))

    shutil.rmtree(tmp, ignore_errors=True)
    failed = [case for case in cases if not case[1]]
    for label, ok, detail in cases:
        print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": {detail}"))
    if failed:
        print(f"selftest: {len(failed)} of {len(cases)} case(s) failed")
        return 1
    print(f"selftest: {len(cases)} case(s) ok, directives, OpenBot and dashboard checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
