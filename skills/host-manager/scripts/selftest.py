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
import subprocess
import sys
import uuid

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "verbs"))
import apply  # noqa: E402
import agents  # noqa: E402
import agents_gate  # noqa: E402
import config  # noqa: E402
import dashboard  # noqa: E402
import dashboard_gate  # noqa: E402
import directives  # noqa: E402
import directives_gate  # noqa: E402
import docker  # noqa: E402
import identity  # noqa: E402
import journal  # noqa: E402
import onboard  # noqa: E402
import prepare  # noqa: E402
import publish  # noqa: E402
import probe  # noqa: E402
import register  # noqa: E402
import setup as setup_script  # noqa: E402
import skill_configs_gate  # noqa: E402
import state  # noqa: E402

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
    runner_id = "agent-00000000-0000-0000-0000-000000000001"
    previous_agent_id = os.environ.get("OPENBOT_AGENT_ID")
    os.environ["OPENBOT_AGENT_ID"] = runner_id
    openbot_store = tmp / "OpenBot"
    openbot_store.mkdir(parents=True, exist_ok=True)
    os.environ["OPENBOT_CONFIG_DIR"] = str(openbot_store)
    directives_file = tmp / "directives.md"
    directives_file.write_text(SOURCE, encoding="utf-8")
    data = json.loads(json.dumps(config.DEFAULTS))
    data["paths"] = {"agents_root": str(tmp / "Agents"),
                     "shared_root": str(tmp / "Shared")}
    data["directives_path"] = str(directives_file)
    data["chat_db_path"] = str(openbot_store / "openbot.db")
    data["agent_email_pattern"] = "{agent}@{host}.example.com"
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
    db.execute("create table projection_agents (agent_id text, agent_json text)")
    db.execute("create table projection_threads (id text)")
    db.execute("insert into projection_thread_messages values ('t1', '2026-12-14T10:00:00')")
    db.execute("insert into projection_agents values (?, ?)",
               (runner_id, json.dumps({"id": runner_id, "name": "Nora"})))
    db.commit()
    db.close()
    line = probe.openbot(store_item, cfg)
    expect("complete chat store is ok", line.status == "ok" and "1 messages" in line.detail,
           str(line))

    ident = identity.resolve(cfg, host="demo-host")
    expected_email = "nora@" + "demo-host.example.com"
    expect("identity builds the commit signature from profile, host and pattern",
           ident["name"] == "Nora" and ident["email"] == expected_email
           and identity.git_args(ident) == [
               "-c", "user.name=Nora", "-c", f"user.email={expected_email}"],
           str(ident))
    expect("identity pattern rejects missing placeholders, unknown tokens and spaces",
           "must contain {host}" in identity.pattern_problem("{agent}@example.com")
           and "unknown placeholder" in identity.pattern_problem("{agent}@{host}.example.com{team}")
           and "whitespace" in identity.pattern_problem("{agent} @{host}.example.com"), "")
    try:
        identity.resolve(dict(cfg, agent_email_pattern=""), host="demo-host")
        empty_identity = None
    except identity.IdentityError as exc:
        empty_identity = exc
    expect("missing agent_email_pattern needs setup and names the --set command",
           empty_identity is not None and empty_identity.code == 2
           and "--set agent_email_pattern" in str(empty_identity), str(empty_identity))
    setup_out = io.StringIO()
    with contextlib.redirect_stdout(setup_out):
        setup_code = setup_script.main(
            ["--set", "agent_email_pattern={agent}@example.com", "--json"])
    expect("setup rejects an email pattern without {host} before writing config",
           setup_code == 1 and "must contain {host}" in setup_out.getvalue(),
           setup_out.getvalue())
    setup_root = tmp / "setup-missing-pattern"
    old_home = os.environ["OPENBOT_SKILLS_HOME"]
    os.environ["OPENBOT_SKILLS_HOME"] = str(setup_root)
    missing_out = io.StringIO()
    with contextlib.redirect_stdout(missing_out):
        missing_setup = setup_script.main(["--directives", "empty", "--json"])
    os.environ["OPENBOT_SKILLS_HOME"] = old_home
    try:
        missing_payload = json.loads(missing_out.getvalue())
    except ValueError:
        missing_payload = {}
    expect("setup asks for agent_email_pattern with exit 2 when only directives are answered",
           missing_setup == 2 and missing_payload.get("status") == "agent_email_pattern_needed"
           and "agent_email_pattern" in missing_payload.get("ask", "")
           and (setup_root / "skills/host-manager/config.json").is_file(),
           missing_out.getvalue())

    saved_missing = json.loads(
        (setup_root / "skills/host-manager/config.json").read_text(encoding="utf-8"))
    expect("setup saves the probed OpenBot folder from OPENBOT_CONFIG_DIR",
           saved_missing["paths"].get("openbot_config") == str(openbot_store),
           str(saved_missing.get("paths")))

    expect("default OpenBot folders follow the operating system",
           str(config.default_openbot_dir("Darwin")).endswith(
               "Library/Application Support/OpenBot")
           and str(config.default_openbot_dir("Windows")).endswith(
               "AppData/Roaming/OpenBot")
           and str(config.default_openbot_dir("Linux")).endswith(".config/OpenBot"),
           str(config.default_openbot_dir("Darwin")))

    fake_home = tmp / "fake-home"
    detected_store = fake_home / ".config" / "OpenBot"
    detected_store.mkdir(parents=True)
    detected_db = sqlite3.connect(str(detected_store / "openbot.db"))
    for table in setup_script.CHAT_TABLES:
        detected_db.execute(f"create table {table} (id text)")
    detected_db.commit()
    detected_db.close()
    detect_root = tmp / "setup-detect"
    old_home = os.environ.get("HOME")
    old_skills_home = os.environ.get("OPENBOT_SKILLS_HOME")
    saved_config_dir = os.environ.pop("OPENBOT_CONFIG_DIR", None)
    os.environ["HOME"] = str(fake_home)
    os.environ["OPENBOT_SKILLS_HOME"] = str(detect_root)
    detect_out = io.StringIO()
    with contextlib.redirect_stdout(detect_out):
        detect_code = setup_script.main([
            "--directives", "empty", "--set", "agent_email_pattern={agent}@{host}.example.com",
            "--json"])
    if old_skills_home is not None:
        os.environ["OPENBOT_SKILLS_HOME"] = old_skills_home
    else:
        os.environ.pop("OPENBOT_SKILLS_HOME", None)
    if saved_config_dir is not None:
        os.environ["OPENBOT_CONFIG_DIR"] = saved_config_dir
    if old_home is not None:
        os.environ["HOME"] = old_home
    try:
        detect_payload = json.loads(detect_out.getvalue())
    except ValueError:
        detect_payload = {}
    expect("setup probes the OS OpenBot folder by looking for openbot.db",
           detect_code == 0
           and detect_payload.get("openbot_config") == str(detected_store)
           and detect_payload.get("chat_db_path") == str(detected_store / "openbot.db"),
           detect_out.getvalue())

    override_store = tmp / "override-openbot"
    override_store.mkdir(parents=True)
    os.environ["OPENBOT_CONFIG_DIR"] = str(override_store)
    override_cfg = dict(cfg, paths=dict(cfg["paths"], openbot_config=str(openbot_store)))
    expect("OPENBOT_CONFIG_DIR overrides the recorded OpenBot folder for one run",
           str(config.openbot_dir(override_cfg)) == str(override_store),
           str(config.openbot_dir(override_cfg)))
    os.environ["OPENBOT_CONFIG_DIR"] = str(openbot_store)

    # Report page template, generator, verify content check and refresh gate.
    page_store = openbot_store / "openbot-dashboard-pages-v1.json"
    item = {"id": "dashboard.content", "kind": "content", "lane": "owner",
            "fix": "run the dashboard generator"}
    page_item = {"id": "dashboard.page.last_run", "kind": "page",
                 "title": "Host verify · son koşu", "lane": "owner", "fix": "write page"}

    empty = dashboard.render_all([], cfg)
    expect("dashboard all names the exact report page title",
           empty["title"] == dashboard.TITLE, str(empty.get("title")))
    expect("empty history page has an empty-result fingerprint",
           dashboard.marker_fingerprint(empty["page"])
           == dashboard.result_fingerprint(None), empty["page"][-80:])

    first_payload = {
        "status": "drift", "exit": 3,
        "declared_version": 7, "accepted_version": 7,
        "counts": {"ok": 15, "drift": 1, "unexpected": 0},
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
    page = dashboard.page_html(entries, cfg)
    expect("page formats local time with the configured timezone",
           "14 Ara 2026 22:08" in page and ">Europe/Istanbul</span>" in page, page[:400])
    utc_cfg = dict(cfg, dashboard_timezone="UTC")
    utc_page = dashboard.page_html(entries, utc_cfg)
    expect("page follows a configured timezone",
           "14 Ara 2026 19:08" in utc_page and ">UTC</span>" in utc_page, utc_page[:400])
    expect("page has summary, stats, drift table, clean summary and recent runs",
           'class="stat bad" data-stat="drift" data-value="1"' in page
           and "<code>dashboard.content</code>" in page
           and ">drift</span>" in page
           and ">owner</td>" in page
           and ">run generator</td>" in page
           and "<code>tool.python3</code>" in page
           and "<code>openbot.chat_store</code>" in page
           and "<code>history.verify</code>" in page
           and "14 Ara 2026 22:08" in page
           and "3" in page
           and dashboard.marker_fingerprint(page)
           == dashboard.result_fingerprint(entries[-1]), page)
    combined = dashboard.render_all(entries, cfg)
    expect("dashboard all carries the page and fingerprint",
           combined["page"] == page
           and combined["fingerprint"] == dashboard.result_fingerprint(entries[-1]),
           str(list(combined)))
    expect("v2 HTML page validates cleanly",
           dashboard.validate_page(page, entries[-1], cfg) == [],
           str(dashboard.validate_page(page, entries[-1], cfg)))
    expect("page without stats block fails the template check",
           any("stats block" in problem for problem in dashboard.validate_page(
               page.replace('<div class="stats"', '<div class="broken"', 1),
               entries[-1], cfg)))
    stale = page.replace(dashboard.marker_line(dashboard.result_fingerprint(entries[-1])),
                         dashboard.marker_line("0" * 16))
    expect("page with an older marker is stale",
           any("stale" in problem for problem in dashboard.validate_page(
               stale, entries[-1], cfg)))

    def write_page(page_entries):
        page_store.write_text(json.dumps({
            "version": 1, "revision": 1,
            "pages": [{
                "id": "p1", "agentId": "agent-test",
                "title": dashboard.TITLE,
                "html": dashboard.page_html(page_entries, cfg),
                "updatedAt": "2026-12-14T19:09:00.000Z",
            }],
            "pendingDeletes": [],
        }), encoding="utf-8")

    write_page(entries)
    expect("verify does not need a dashboard card store",
           not (openbot_store / "openbot-dashboard-v1.json").exists())
    line = probe.dashboard_content(item, cfg)
    expect("verify marks a templated current page ok",
           line.status == "ok"
           and dashboard.result_fingerprint(entries[-1]) in line.detail
           and "card" not in line.detail, str(line))
    line = probe.dashboard(page_item)
    expect("verify reports the report page present by exact title",
           line.status == "ok" and "page p1 present" in line.detail, str(line))

    original_pages = json.loads(page_store.read_text(encoding="utf-8"))
    changed = json.loads(json.dumps(original_pages))
    changed["pages"][0]["html"] = stale
    page_store.write_text(json.dumps(changed), encoding="utf-8")
    line = probe.dashboard_content(item, cfg)
    expect("stale page is drift",
           line.status == "drift" and "stale" in line.detail, str(line))
    changed = json.loads(json.dumps(original_pages))
    changed["pages"][0]["html"] = page.replace('<div class="stats"', '<div class="broken"', 1)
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
    line = probe.dashboard(page_item)
    expect("renamed page is missing under its exact title",
           line.status == "missing" and "no page titled" in line.detail, str(line))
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
    changed["pages"][0]["html"] = stale
    page_store.write_text(json.dumps(changed), encoding="utf-8")
    _, lines = run(dashboard_gate, [])
    expect("dashboard gate wakes on a stale page",
           awake(lines) and "stale" in " ".join(lines), "\n".join(lines[-2:]))
    page_store.write_text(json.dumps(original_pages), encoding="utf-8")

    second_payload = json.loads(json.dumps(first_payload))
    second_payload["status"] = "ok"
    second_payload["exit"] = 0
    second_payload["counts"] = {"ok": 16, "drift": 0, "unexpected": 0}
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
    write_page(entries2)
    _, lines = run(dashboard_gate, [])
    expect("dashboard gate sleeps after the page matches the new result",
           asleep(lines), "\n".join(lines[-2:]))

    fresh_payload = json.loads(json.dumps(second_payload))
    fresh_payload["counts"] = {"ok": 16, "drift": 0, "unexpected": 0}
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
    line = probe.dashboard_content(item, cfg)
    expect("page stays current across a repeated clean result with new detail text",
           line.status == "ok", str(line))
    _, lines = run(dashboard_gate, [])
    expect("dashboard gate sleeps when only volatile detail text changed",
           asleep(lines), "\n".join(lines[-2:]))

    # Docker template render and drift check on a throwaway hosts repository.
    hosts_repo = tmp / "hosts-repo"
    schema_dir = hosts_repo / "schema"
    schema_dir.mkdir(parents=True)
    (schema_dir / "host.schema.json").write_text(json.dumps({
        "type": "object",
        "required": ["schema", "host", "os", "runtime", "paths", "repos", "accounts",
                     "checks_disabled", "state_version"],
        "additionalProperties": False,
        "properties": {
            "schema": {"enum": [2, 3]},
            "host": {"type": "string", "pattern": "^[a-z0-9][a-z0-9-]{1,30}$"},
            "os": {"enum": ["linux", "macos", "windows"]},
            "runtime": {"enum": ["docker", "native"]},
            "paths": {
                "type": "object",
                "required": ["agents_root", "shared_root"],
                "additionalProperties": False,
                "properties": {
                    "agents_root": {"type": "string", "minLength": 1},
                    "shared_root": {"type": "string", "minLength": 1},
                    "openbot_config": {"type": "string", "minLength": 1},
                },
            },
            "repos": {"type": "array"},
            "accounts": {"type": "array"},
            "checks_disabled": {"type": "array"},
            "state_version": {"type": "integer", "minimum": 0},
        },
    }, indent=2) + "\n", encoding="utf-8")
    template_dir = hosts_repo / "templates" / "docker"
    template_dir.mkdir(parents=True)
    (template_dir / "names.json").write_text(json.dumps({
        "schema": 1,
        "defaults": {
            "project": "openbot-{{host}}",
            "image": "openbot-{{host}}:latest",
            "container": "openbot-{{host}}",
            "hostname": "openbot-{{host}}",
            "network": "openbot-{{host}}-net",
            "volume": "openbot-{{host}}-data",
            "base_image": "ghcr.io/example/openbot:latest",
        },
    }, indent=2) + "\n", encoding="utf-8")
    (template_dir / "Dockerfile").write_text(
        "FROM {{base_image}}\nRUN echo {{host}}\n", encoding="utf-8")
    (template_dir / "docker-compose.yml").write_text(
        'name: "{{project}}"\nservices:\n  openbot:\n    image: "{{image}}"\n'
        '    container_name: "{{container}}"\n    hostname: "{{hostname}}"\n'
        'networks:\n  default:\n    name: "{{network}}"\n'
        'volumes:\n  openbot_data:\n    name: "{{volume}}"\n', encoding="utf-8")
    (template_dir / "README.md").write_text("README mentions {{not_a_name}} but is not rendered\n",
                                            encoding="utf-8")
    for name, os_code, runtime in (("demo-host", "linux", "docker"),
                                   ("win-box", "windows", "native"),
                                   ("bare", "linux", "docker")):
        host_dir = hosts_repo / "hosts" / name
        host_dir.mkdir(parents=True)
        (host_dir / "host.json").write_text(json.dumps({
            "schema": 2, "host": name, "os": os_code, "runtime": runtime,
        }, indent=2) + "\n", encoding="utf-8")

    def git_in_repo(*args):
        return subprocess.run(["git", "-C", str(hosts_repo), *args],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)

    git_in_repo("init", "-q")
    git_in_repo("config", "user.name", "Selftest")
    git_in_repo("config", "user.email", "selftest")
    git_in_repo("add", "-A")
    git_in_repo("commit", "-q", "-m", "fixture")

    def last_git_identity():
        done = git_in_repo("log", "-1", "--format=%an <%ae>|%cn <%ce>")
        return done.stdout.decode("utf-8", "replace").strip()

    def signed_as(host):
        pair = f"Nora <nora@{host}.example.com>"
        return f"{pair}|{pair}"

    def docker_call(**opts):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = docker.run(opts)
        body = out.getvalue()
        return code, [line for line in body.splitlines() if line.strip()], body

    code, lines, body = docker_call(sub="check", repo=str(hosts_repo))
    expect("docker check marks an unrendered docker host and a missing-folder native shape",
           code == 3 and any("hosts/demo-host: missing docker folder" in line for line in lines)
           and any("hosts/win-box: native host, no docker folder" in line for line in lines)
           and not any("hosts/win-box:" in line and "missing" in line for line in lines),
           body)

    code, lines, body = docker_call(sub="render", repo=str(hosts_repo), host="win-box")
    expect("render refuses a native host and writes nothing",
           code == 1 and "runtime native" in body and not (hosts_repo / "hosts/win-box/docker").exists(),
           body)
    code, lines, body = docker_call(sub="render", repo=str(hosts_repo), host="ghost")
    expect("render refuses a host that has not registered",
           code == 1 and "register the host first" in body, body)

    before_commits = git_in_repo("rev-list", "--count", "HEAD").stdout.strip()
    code, lines, body = docker_call(sub="render", repo=str(hosts_repo), host="demo-host",
                                    dry_run=True)
    expect("render --dry-run plans the files and writes nothing",
           code == 0 and "write" in body and "would touch 2 file(s)" in body
           and not (hosts_repo / "hosts/demo-host/docker").exists(), body)

    code, lines, body = docker_call(sub="render", repo=str(hosts_repo), host="demo-host")
    rendered_dir = hosts_repo / "hosts/demo-host/docker"
    dockerfile = (rendered_dir / "Dockerfile").read_text(encoding="utf-8")
    compose = (rendered_dir / "docker-compose.yml").read_text(encoding="utf-8")
    expect("render writes both files with a generated header and resolved names",
           code == 0 and "committed" in body
           and dockerfile.startswith("# Generated by `hm docker render --host demo-host`")
           and "FROM ghcr.io/example/openbot:latest" in dockerfile
           and 'container_name: "openbot-demo-host"' in compose
           and 'name: "openbot-demo-host-net"' in compose
           and 'name: "openbot-demo-host-data"' in compose
           and 'image: "openbot-demo-host:latest"' in compose
           and "{{" not in dockerfile and "{{" not in compose,
           dockerfile[:160] + compose[:160])
    after_commits = git_in_repo("rev-list", "--count", "HEAD").stdout.strip()
    expect("render commits only after writing",
           int(after_commits) == int(before_commits) + 1, f"{before_commits} -> {after_commits}")
    expect("render signs its commit with the running agent name and host email",
           last_git_identity() == signed_as("demo-host"), last_git_identity())

    code, lines, body = docker_call(sub="render", repo=str(hosts_repo), host="demo-host")
    expect("a second render reports no change and makes no commit",
           code == 0 and "already rendered, no change" in body
           and git_in_repo("rev-list", "--count", "HEAD").stdout.strip() == after_commits, body)

    code, lines, body = docker_call(sub="check", repo=str(hosts_repo), host="demo-host")
    expect("docker check is clean for a rendered docker host",
           code == 0 and "hosts/demo-host: matches fresh render (2 files)" in body
           and "DRIFT\n  none" in body, body)

    compose_path = rendered_dir / "docker-compose.yml"
    original_compose = compose_path.read_bytes()
    compose_path.write_text(compose + "# hand edit\n", encoding="utf-8")
    code, lines, body = docker_call(sub="check", repo=str(hosts_repo), host="demo-host")
    expect("docker check reports a hand-edited rendered file as drift",
           code == 3 and "hosts/demo-host: out of date docker/docker-compose.yml" in body, body)
    code, lines, body = docker_call(sub="render", repo=str(hosts_repo), host="demo-host",
                                    dry_run=True)
    expect("render --dry-run does not repair drift",
           code == 0 and "update" in body and compose_path.read_bytes() != original_compose, body)
    code, lines, body = docker_call(sub="render", repo=str(hosts_repo), host="demo-host")
    expect("render restores the file byte for byte",
           code == 0 and compose_path.read_bytes() == original_compose, body)

    stray = rendered_dir / "docker-compose.override.yml"
    stray.write_text("services: {}\n", encoding="utf-8")
    code, lines, body = docker_call(sub="check", repo=str(hosts_repo), host="demo-host")
    expect("docker check reports an extra file in the rendered folder",
           code == 3 and "unexpected file docker/docker-compose.override.yml" in body, body)
    code, lines, body = docker_call(sub="render", repo=str(hosts_repo), host="demo-host")
    expect("render removes an extra file it did not produce",
           code == 0 and "remove" in body and not stray.exists(), body)

    compose_path.unlink()
    code, lines, body = docker_call(sub="check", repo=str(hosts_repo), host="demo-host")
    expect("docker check reports a missing rendered file",
           code == 3 and "missing docker/docker-compose.yml" in body, body)
    docker_call(sub="render", repo=str(hosts_repo), host="demo-host")
    expect("render restores a missing rendered file",
           compose_path.is_file() and compose_path.read_bytes() == original_compose, "")

    native_docker = hosts_repo / "hosts/win-box/docker"
    native_docker.mkdir()
    code, lines, body = docker_call(sub="check", repo=str(hosts_repo), host="win-box")
    expect("docker check flags a docker folder on a native host",
           code == 3 and "native host carries a docker folder" in body, body)
    native_docker.rmdir()

    (template_dir / "extra.conf").write_text("bad {{missing_name}}\n", encoding="utf-8")
    code, lines, body = docker_call(sub="render", repo=str(hosts_repo), host="demo-host")
    expect("an unknown placeholder stops the render before writing",
           code == 1 and "names.json does not define" in body
           and not (rendered_dir / "extra.conf").exists(), body)
    (template_dir / "extra.conf").unlink()
    good_names = (template_dir / "names.json").read_text(encoding="utf-8")
    (template_dir / "names.json").write_text("{not json", encoding="utf-8")
    code, lines, body = docker_call(sub="check", repo=str(hosts_repo))
    expect("a broken names.json is an error, not drift",
           code == 1 and "not valid JSON" in body, body)
    (template_dir / "names.json").write_text(good_names, encoding="utf-8")

    code, lines, body = docker_call(sub="check", repo=str(hosts_repo), host="demo-host")
    expect("docker check ignores README.md as a template",
           code == 0 and "matches fresh render (2 files)" in body, body)

    original_template = (template_dir / "docker-compose.yml").read_text(encoding="utf-8")
    original_dockerfile_template = (template_dir / "Dockerfile").read_text(encoding="utf-8")
    (template_dir / "docker-compose.yml").write_text(
        original_template.replace('container_name: "{{container}}"',
                                  "container_name: openbot-cennet"), encoding="utf-8")
    code, lines, body = docker_call(sub="check", repo=str(hosts_repo), host="demo-host")
    expect("docker check refuses a fixed container_name and names file and token",
           code == 1 and "templates/docker/docker-compose.yml" in body
           and "container_name" in body and "DRIFT" not in body, body)
    code, lines, body = docker_call(sub="render", repo=str(hosts_repo), host="demo-host")
    expect("docker render refuses a fixed container_name before writing",
           code == 1 and "container_name" in body, body)
    (template_dir / "docker-compose.yml").write_text(original_template, encoding="utf-8")

    trigger_file = template_dir / "extra.yml"
    trigger_file.write_text("services:\n  openbot:\n    trigger:\n      watch: docker\n",
                            encoding="utf-8")
    code, lines, body = docker_call(sub="render", repo=str(hosts_repo), host="demo-host")
    expect("docker render refuses a trigger block and names file and token",
           code == 1 and "templates/docker/extra.yml" in body and "trigger" in body, body)
    trigger_file.unlink()
    (template_dir / ".openbot-trigger").write_text("redeploy\n", encoding="utf-8")
    code, lines, body = docker_call(sub="check", repo=str(hosts_repo))
    expect("docker check refuses a retired trigger file",
           code == 1 and "templates/docker/.openbot-trigger" in body and "trigger" in body, body)
    (template_dir / ".openbot-trigger").unlink()

    (template_dir / "Dockerfile").write_text(
        original_dockerfile_template + "RUN test -x desk/serve.sh\n", encoding="utf-8")
    code, lines, body = docker_call(sub="check", repo=str(hosts_repo), host="demo-host")
    expect("docker check refuses a desk/serve.sh hook and names file and token",
           code == 1 and "templates/docker/Dockerfile" in body
           and "desk/serve.sh" in body, body)
    (template_dir / "Dockerfile").write_text(original_dockerfile_template, encoding="utf-8")

    code, lines, body = docker_call(sub="check", repo=str(hosts_repo), host="demo-host")
    expect("clean template passes again after retired artifacts are removed",
           code == 0 and "matches fresh render (2 files)" in body, body)

    def prepare_call(**opts):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = prepare.run(opts)
        body = out.getvalue()
        return code, [line for line in body.splitlines() if line.strip()], body

    code, lines, body = prepare_call(repo=str(hosts_repo))
    expect("prepare refuses a run without a host name",
           code == 1 and "--host <name> is required" in body, body)

    commits_before_prepare = git_in_repo("rev-list", "--count", "HEAD").stdout.strip()
    code, lines, body = prepare_call(host="test01", repo=str(hosts_repo),
                                     runtime="docker", dry_run=True)
    expect("prepare --dry-run plans host.json and docker files and writes nothing",
           code == 0 and "write" in body and "would touch 3 file(s)" in body
           and not (hosts_repo / "hosts/test01").exists(), body)

    code, lines, body = prepare_call(host="test01", repo=str(hosts_repo), runtime="docker")
    host_file = hosts_repo / "hosts/test01/host.json"
    doc = json.loads(host_file.read_text(encoding="utf-8"))
    compose01 = (hosts_repo / "hosts/test01/docker/docker-compose.yml").read_text(encoding="utf-8")
    expect("prepare writes an empty first-state host file and its rendered docker folder",
           code == 0 and "committed" in body
           and doc["host"] == "test01" and doc["os"] == config.machine_os()
           and doc["runtime"] == "docker"
           and doc["paths"] == {"agents_root": str(tmp / "Agents"),
                                "shared_root": str(tmp / "Shared")}
           and doc["repos"] == [] and doc["accounts"] == [] and doc["checks_disabled"] == []
           and doc["state_version"] == state.load()["version"]
           and 'container_name: "openbot-test01"' in compose01,
           body + json.dumps(doc))
    after_prepare = git_in_repo("rev-list", "--count", "HEAD").stdout.strip()
    expect("prepare commits the host folder once",
           int(after_prepare) == int(commits_before_prepare) + 1,
           f"{commits_before_prepare} -> {after_prepare}")
    expect("prepare signs its commit with the running agent name and host email",
           last_git_identity() == signed_as("test01"), last_git_identity())

    code, lines, body = prepare_call(host="test01", repo=str(hosts_repo), runtime="docker")
    expect("a second prepare reports no change and makes no commit",
           code == 0 and "already prepared, no change" in body
           and git_in_repo("rev-list", "--count", "HEAD").stdout.strip() == after_prepare, body)

    code, lines, body = docker_call(sub="check", repo=str(hosts_repo), host="test01")
    expect("docker check accepts the folder prepare rendered",
           code == 0 and "matches fresh render (2 files)" in body, body)

    code, lines, body = prepare_call(host="test01", repo=str(hosts_repo),
                                     runtime="docker", state_version=99)
    expect("prepare refuses to overwrite a registered host file without --force",
           code == 1 and "already exists and differs" in body
           and json.loads(host_file.read_text(encoding="utf-8"))["state_version"] != 99, body)
    code, lines, body = prepare_call(host="test01", repo=str(hosts_repo),
                                     runtime="docker", state_version=99, force=True)
    expect("prepare --force writes the new host declaration",
           code == 0 and json.loads(host_file.read_text(encoding="utf-8"))["state_version"] == 99,
           body)

    code, lines, body = prepare_call(host="win-box2", repo=str(hosts_repo),
                                     os_code="windows", runtime="native")
    expect("prepare for a native host writes host.json only",
           code == 0 and (hosts_repo / "hosts/win-box2/host.json").is_file()
           and not (hosts_repo / "hosts/win-box2/docker").exists(), body)

    def register_call(**opts):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = register.run(opts)
        body = out.getvalue()
        return code, body

    register_cfg = dict(cfg, paths=dict(cfg["paths"], openbot_config=str(openbot_store)))
    config.save(register_cfg)
    code, body = register_call(name="reg-host", repo=str(hosts_repo))
    registered = json.loads((hosts_repo / "hosts/reg-host/host.json").read_text(encoding="utf-8")) \
        if (hosts_repo / "hosts/reg-host/host.json").is_file() else {}
    expect("register signs its commit with the running agent name and host email",
           code == 0 and "committed" in body
           and last_git_identity() == signed_as("reg-host")
           and (hosts_repo / "hosts/reg-host/host.json").is_file(), body)
    expect("register writes schema 3 and paths.openbot_config into the host record",
           registered.get("schema") == 3
           and registered.get("paths", {}).get("openbot_config") == str(openbot_store),
           json.dumps(registered.get("paths", {})))
    config.save(cfg)

    # Agents folder export into the hosts repository clone.
    db = sqlite3.connect(cfg["chat_db_path"])
    db.execute("insert into projection_agents values (?, ?)",
               (workspace_a.name, json.dumps({
                   "id": workspace_a.name, "name": "A",
                   "title": "Test agent", "provider": "test",
                   "model": "test-model",
                   "avatarUrl": "openbot-avatar://agent/agent-aaa?v=v1"})))
    db.execute("insert into projection_agents values (?, ?)",
               (workspace_b.name, json.dumps({"id": workspace_b.name, "name": "B"})))
    db.commit()
    db.close()
    (workspace_a / "_my_agent_notes.md").write_text("# Agent Notes: A\n", encoding="utf-8")
    (workspace_a / "scripts").mkdir(exist_ok=True)
    (workspace_a / "scripts" / "helper.sh").write_text("#!/bin/sh\necho hi\n", encoding="utf-8")
    agents_cfg = dict(cfg, host_name="demo-host", hosts_repo=str(hosts_repo))
    config.save(agents_cfg)

    recorded_store = tmp / "recorded-openbot"
    recorded_store.mkdir(parents=True)
    shutil.copy2(cfg["chat_db_path"], recorded_store / "openbot.db")
    (recorded_store / "avatars" / "agents" / workspace_a.name).mkdir(parents=True)
    (recorded_store / "avatars" / "agents" / workspace_a.name / "v1.png").write_bytes(
        b"\x89PNG\r\n\x1a\nrecorded-avatar")
    (recorded_store / dashboard.PAGE_STORE).write_text(json.dumps({
        "version": 1, "revision": 1,
        "pages": [{"id": "rec1", "agentId": "agent-test", "title": dashboard.TITLE,
                   "html": "<p>recorded</p>", "updatedAt": "2026-12-14T19:09:00.000Z"}],
        "pendingDeletes": [],
    }), encoding="utf-8")
    record_doc = {
        "schema": 3, "host": "demo-host", "os": "linux", "runtime": "docker",
        "paths": {"agents_root": str(tmp / "Agents"),
                  "shared_root": str(tmp / "Shared"),
                  "openbot_config": str(recorded_store)},
        "repos": [], "accounts": [], "checks_disabled": [], "state_version": 0,
    }
    (hosts_repo / "hosts" / "demo-host" / "host.json").write_text(
        json.dumps(record_doc, indent=2) + "\n", encoding="utf-8")

    saved_config_dir = os.environ.pop("OPENBOT_CONFIG_DIR", None)
    try:
        expect("host record openbot_config drives the OpenBot folder and chat store",
               str(config.openbot_dir(agents_cfg)) == str(recorded_store)
               and str(probe.chat_store_path(agents_cfg))
               == str(recorded_store / "openbot.db"),
               f"{config.openbot_dir(agents_cfg)} / {probe.chat_store_path(agents_cfg)}")
        page_line = probe.dashboard(page_item)
        page_row, page_error = dashboard.find_page(dashboard.TITLE)
        expect("dashboard page store is read from the recorded OpenBot folder",
               page_line.status == "ok" and page_row is not None
               and page_error == ""
               and skill_configs_gate.page_store_path()
               == recorded_store / dashboard.PAGE_STORE,
               f"{page_line.detail} / {page_error}")
        fallback_cfg = dict(agents_cfg, host_name="",
                            paths=dict(agents_cfg["paths"], openbot_config=""))
        fallback_chat = dict(fallback_cfg, chat_db_path=str(cfg["chat_db_path"]))
        expect("missing host record falls back to the previous path behavior",
               config.openbot_dir(fallback_cfg) == config.default_openbot_dir()
               and str(probe.chat_store_path(fallback_chat)) == str(cfg["chat_db_path"]),
               f"{config.openbot_dir(fallback_cfg)} / {probe.chat_store_path(fallback_chat)}")
    finally:
        pass

    def agents_call(**opts):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = agents.run(opts)
        body = out.getvalue()
        return code, [line for line in body.splitlines() if line.strip()], body

    code, lines, body = agents_call(sub="check")
    expect("agents check reports drift before the first sync",
           code == 3 and "drift:" in body and "to write" in body, body)
    expect("agents check writes nothing",
           not (hosts_repo / "hosts/demo-host/agents").exists(), body)
    code, lines, body = agents_call(sub="sync", dry_run=True)
    expect("agents sync --dry-run writes nothing",
           code == 0 and "dry run" in body
           and not (hosts_repo / "hosts/demo-host/agents").exists(), body)

    commits_before_agents = git_in_repo("rev-list", "--count", "HEAD").stdout.strip()
    code, lines, body = agents_call(sub="sync")
    agents_dir = hosts_repo / "hosts/demo-host/agents"
    setup_path = agents_dir / "a/setup.json"
    setup_doc = json.loads(setup_path.read_text(encoding="utf-8")) if setup_path.is_file() else {}
    expect("agents sync writes agent profiles, rules, notes and scripts",
           code == 0 and (agents_dir / "a/AGENTS.md").is_file()
           and (agents_dir / "a/_my_agent_notes.md").is_file()
           and (agents_dir / "a/scripts/helper.sh").is_file()
           and (agents_dir / ".sync-manifest.json").is_file()
           and setup_doc.get("name") == "A" and setup_doc.get("title") == "Test agent",
           body)
    expect("agents sync reads the avatar from the recorded OpenBot folder",
           (agents_dir / "a/avatar.png").is_file()
           and (agents_dir / "a/avatar.png").read_bytes().endswith(b"recorded-avatar"),
           body)
    expect("agents sync leaves host.json and docker untouched",
           (hosts_repo / "hosts/demo-host/host.json").is_file()
           and not (agents_dir / "host.json").exists()
           and not (agents_dir / "docker").exists(), body)
    after_agents = git_in_repo("rev-list", "--count", "HEAD").stdout.strip()
    expect("agents sync commits its folder once",
           int(after_agents) == int(commits_before_agents) + 1,
           f"{commits_before_agents} -> {after_agents}")
    expect("agents sync signs its commit with the running agent name and host email",
           last_git_identity() == signed_as("demo-host"), last_git_identity())

    code, lines, body = agents_call(sub="sync")
    expect("a second agents sync reports no change and makes no commit",
           code == 0 and "in sync: nothing to write or remove" in body
           and git_in_repo("rev-list", "--count", "HEAD").stdout.strip() == after_agents, body)
    code, lines, body = agents_call(sub="check")
    expect("agents check is clean after sync",
           code == 0 and "in sync: nothing to write or remove" in body, body)
    _, lines = run(agents_gate, [])
    expect("agents gate sleeps when the folder is current", asleep(lines), "\n".join(lines))

    (workspace_a / "scripts" / "helper.sh").write_text("#!/bin/sh\necho changed\n",
                                                      encoding="utf-8")
    config.save(dict(agents_cfg, agent_email_pattern=""))
    commits_before_refusal = git_in_repo("rev-list", "--count", "HEAD").stdout.strip()
    code, lines, body = agents_call(sub="sync")
    expect("agents sync exits 2 on a missing email pattern before writing anything",
           code == 2 and "agent_email_pattern" in body
           and "--set agent_email_pattern" in body
           and "echo changed" not in (agents_dir / "a/scripts/helper.sh").read_text(encoding="utf-8")
           and git_in_repo("rev-list", "--count", "HEAD").stdout.strip() == commits_before_refusal,
           body)
    config.save(agents_cfg)
    _, lines = run(agents_gate, [])
    expect("agents gate wakes on a changed workspace script", awake(lines), "\n".join(lines))
    code, lines, body = agents_call(sub="check")
    expect("agents check reports the changed file as drift",
           code == 3 and "a/scripts/helper.sh" in body, body)
    code, lines, body = agents_call(sub="sync")
    expect("agents sync commits the change",
           code == 0 and int(git_in_repo("rev-list", "--count", "HEAD").stdout.strip())
           == int(after_agents) + 1, body)

    (workspace_a / "scripts" / ".env").write_text("TOKEN=not-real\n", encoding="utf-8")
    code, lines, body = agents_call(sub="sync")
    expect("agents sync refuses credential-looking files before writing",
           code == 1 and "credential" in body, body)
    (workspace_a / "scripts" / ".env").unlink()

    # Workspace gate before cloning an agent-scoped repository.
    gate_workspace = tmp / "Agents" / "agent-aaa"
    gate_own = gate_workspace / "developer" / "demo-repo"
    gate_allowed = str(gate_own.resolve())
    expect("workspace gate allows the agent's own developer/<repo> checkout",
           apply.workspace_gate(gate_workspace, gate_own) == "", gate_allowed)
    refusal = apply.workspace_gate(gate_workspace, tmp / "Shared" / "demo-repo")
    expect("workspace gate refuses a shared copy and names the allowed path",
           "refused:" in refusal and "shared copy" in refusal
           and f"allowed clone path: {gate_allowed}" in refusal, refusal)
    refusal = apply.workspace_gate(gate_workspace,
                                   tmp / "Agents" / "agent-bbb" / "developer" / "demo-repo")
    expect("workspace gate refuses another agent's folder and names the allowed path",
           "refused:" in refusal and "another agent's folder" in refusal
           and f"allowed clone path: {gate_allowed}" in refusal, refusal)

    # Onboard prints four values from the live config and writes nothing.
    onboard_cfg = dict(agents_cfg, hosts_remote="https://example.com/example-hosts.git")
    config.save(onboard_cfg)

    def onboard_call(**opts):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = onboard.run(opts)
        return code, out.getvalue()

    before_files = sorted(str(path) for path in tmp.rglob("*"))
    code, body = onboard_call(host="home-office")
    shared_root = config.resolve_paths(onboard_cfg).get("shared_root") or ""
    source = pathlib.Path(onboard.__file__).read_text(encoding="utf-8")
    expect("onboard fills the four values and names the README section",
           code == 0 and "host: home-office" in body
           and "First clone on an OpenBot host" in body
           and str(config.config_path()) in body
           and shared_root in body and shared_root != ""
           and "https://example.com/example-hosts.git" in body
           and "(repository example-hosts)" in body and "{{" not in body
           and "bin/hm " not in body and "scripts/setup.py" not in body
           and "cemcakirlar" not in body,
           body[:500])
    expect("onboard keeps no host name in its source and writes no files",
           sorted(str(path) for path in tmp.rglob("*")) == before_files
           and "home-office" not in source
           and "cennet" not in source
           and "cemcakirlar" not in source
           and "onboarding-prompt.md" not in source, "")
    code, body = onboard_call()
    expect("onboard defaults the host name to host_name in the config",
           code == 0 and "host: demo-host" in body, body[:200])
    code, body = onboard_call(host="a")
    expect("onboard refuses a slug that is too short", code == 1 and "host slug" in body, body)
    code, body = onboard_call(host="abcdef123456")
    expect("onboard refuses a container id as a host name",
           code == 1 and "container id" in body, body)
    config.save(dict(onboard_cfg, host_name="", hosts_remote=""))
    code, body = onboard_call()
    expect("onboard asks for a host name when none is set",
           code == 2 and "ASK:" in body, body)
    code, body = onboard_call(host="home-office")
    expect("onboard refuses an empty hosts remote",
           code == 1 and "hosts_remote is empty" in body, body)
    config.config_path().unlink()
    code, body = onboard_call(host="home-office")
    expect("onboard without config exits 2 with the setup command",
           code == 2 and "scripts/setup.py" in body, body)

    # --push opens one pull request and leaves the remote main branch untouched.
    publish_root = tmp / "publish"
    remote = publish_root / "remote.git"
    clone = publish_root / "clone"
    bin_dir = publish_root / "bin"
    bin_dir.mkdir(parents=True)
    gh_log = publish_root / "gh.log"
    gh_state = publish_root / "gh.json"
    gh_log.write_text("", encoding="utf-8")
    gh_state.write_text("[]", encoding="utf-8")
    (bin_dir / "gh").write_text(
        "#!" + "/" + "usr/bin/env python3\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "log = Path(os.environ['HM_GH_LOG'])\n"
        "state_path = Path(os.environ['HM_GH_STATE'])\n"
        "args = sys.argv[1:]\n"
        "log.write_text(log.read_text() + ' '.join(args) + '\\n')\n"
        "state = json.loads(state_path.read_text() or '[]')\n"
        "def flag(name):\n"
        "    if name in args:\n"
        "        return args[args.index(name) + 1]\n"
        "    return ''\n"
        "if args[:2] == ['pr', 'list']:\n"
        "    rows = [row for row in state if row['head'] == flag('--head')\n"
        "            and row['base'] == flag('--base') and row['state'] == 'open']\n"
        "    print(json.dumps([{'number': row['number'], 'url': row['url']} for row in rows]))\n"
        "    sys.exit(0)\n"
        "if args[:2] == ['pr', 'create']:\n"
        "    number = len(state) + 1\n"
        "    url = 'https://example.com/hosts/pull/%d' % number\n"
        "    state.append({'number': number, 'url': url, 'head': flag('--head'),\n"
        "                  'base': flag('--base'), 'body': flag('--body'), 'state': 'open'})\n"
        "    state_path.write_text(json.dumps(state))\n"
        "    print(url)\n"
        "    sys.exit(0)\n"
        "if args[:2] == ['pr', 'edit']:\n"
        "    number = int(args[2])\n"
        "    for row in state:\n"
        "        if row['number'] == number:\n"
        "            row['body'] = flag('--body')\n"
        "    state_path.write_text(json.dumps(state))\n"
        "    sys.exit(0)\n"
        "sys.stderr.write('unexpected gh args\\n')\n"
        "sys.exit(2)\n",
        encoding="utf-8")
    os.chmod(bin_dir / "gh", 0o755)

    def git_publish(repo, *args):
        return subprocess.run(["git", "-C", str(repo), *args],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)

    def publish_rev(repo, ref):
        done = git_publish(repo, "rev-parse", "--verify", ref)
        return done.stdout.decode().strip() if done.returncode == 0 else ""

    remote.mkdir(parents=True)
    git_publish(remote, "init", "--bare", "-q", "-b", "main")
    clone.mkdir(parents=True)
    git_publish(clone, "init", "-q", "-b", "main")
    git_publish(clone, "remote", "add", "origin", str(remote))
    git_publish(clone, "config", "user.name", "Selftest")
    git_publish(clone, "config", "user.email", "selftest")
    git_publish(clone, "config", "commit.gpgsign", "false")
    (clone / "scripts").mkdir()
    (clone / "scripts" / "doctor.py").write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
    (clone / "README").write_text("fixture\n", encoding="utf-8")
    git_publish(clone, "add", "-A")
    git_publish(clone, "commit", "-q", "-m", "fixture")
    git_publish(clone, "push", "--quiet", "origin", "main")
    base_sha = publish_rev(remote, "refs/heads/main")
    note = clone / "hosts" / "demo-host" / "agents" / "note.txt"
    note.parent.mkdir(parents=True)
    note.write_text("one\n", encoding="utf-8")
    git_publish(clone, "add", "-A")
    git_publish(clone, "commit", "-q", "-m", "hosts: sync demo-host agents")
    identity_args = ("-c", "user.name=Nora",
                     "-c", "user.email=" + "nora" + "@" + "demo-host.example.com")
    saved_path = os.environ.get("PATH", "")
    os.environ["PATH"] = str(bin_dir) + os.pathsep + saved_path
    os.environ["HM_GH_LOG"] = str(gh_log)
    os.environ["HM_GH_STATE"] = str(gh_state)
    try:
        label, url, problem = publish.offer(
            clone, "demo-host", "agents", "hosts: sync demo-host agents", "Nora", identity_args)
        remote_branch = publish_rev(remote, "refs/heads/demo-host/agents")
        expect("publish opens one request and leaves remote main untouched",
               problem == "" and label == "demo-host/agents"
               and url == "https://example.com/hosts/pull/1"
               and publish_rev(remote, "refs/heads/main") == base_sha
               and remote_branch != ""
               and publish_rev(clone, "HEAD") == base_sha
               and note.read_text(encoding="utf-8") == "one\n",
               problem or url)
        pulls = json.loads(gh_state.read_text(encoding="utf-8"))
        expect("publish body names the agent and the host",
               len(pulls) == 1 and pulls[0]["body"].startswith("from:nora@demo-host\n")
               and pulls[0]["head"] == "demo-host/agents",
               pulls[0]["body"][:80] if pulls else "")
        note.write_text("two\n", encoding="utf-8")
        git_publish(clone, "add", "-A")
        git_publish(clone, "commit", "-q", "-m", "hosts: sync demo-host agents")
        label, url, problem = publish.offer(
            clone, "demo-host", "agents", "hosts: sync demo-host agents", "Nora", identity_args)
        log = gh_log.read_text(encoding="utf-8")
        pulls = json.loads(gh_state.read_text(encoding="utf-8"))
        shown = publish_rev(remote, "refs/heads/demo-host/agents")
        tip = git_publish(remote, "show", "refs/heads/demo-host/agents:hosts/demo-host/agents/note.txt")
        expect("a second publish updates the open request and still skips main",
               problem == "" and url == "https://example.com/hosts/pull/1"
               and log.count("pr create") == 1 and log.count("pr edit") == 1
               and len(pulls) == 1
               and publish_rev(remote, "refs/heads/main") == base_sha
               and shown != remote_branch
               and tip.stdout.decode() == "two\n"
               and note.read_text(encoding="utf-8") == "two\n",
               problem or log)
        published = shown
        (clone / "scripts" / "doctor.py").write_text(
            "import sys\nsys.exit(1)\n# DOCTOR_RED\n", encoding="utf-8")
        git_publish(clone, "add", "-A")
        git_publish(clone, "commit", "-q", "-m", "hosts: sync demo-host agents")
        label, url, problem = publish.offer(
            clone, "demo-host", "agents", "hosts: sync demo-host agents", "Nora", identity_args)
        local_doctor = git_publish(clone, "show", "refs/heads/demo-host/agents:scripts/doctor.py")
        expect("a red doctor does not update the remote branch or main",
               label == "" and url == "" and "doctor" in problem
               and publish_rev(remote, "refs/heads/main") == base_sha
               and publish_rev(remote, "refs/heads/demo-host/agents") == published
               and publish_rev(clone, "HEAD") == base_sha
               and "DOCTOR_RED" not in (clone / "scripts" / "doctor.py").read_text(encoding="utf-8")
               and "DOCTOR_RED" in local_doctor.stdout.decode()
               and gh_log.read_text(encoding="utf-8").count("pr create") == 1,
               problem)
    finally:
        os.environ["PATH"] = saved_path
        os.environ.pop("HM_GH_LOG", None)
        os.environ.pop("HM_GH_STATE", None)

    if saved_config_dir is not None:
        os.environ["OPENBOT_CONFIG_DIR"] = saved_config_dir
    shutil.rmtree(tmp, ignore_errors=True)
    if previous_agent_id is None:
        os.environ.pop("OPENBOT_AGENT_ID", None)
    else:
        os.environ["OPENBOT_AGENT_ID"] = previous_agent_id
    failed = [case for case in cases if not case[1]]
    for label, ok, detail in cases:
        print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": {detail}"))
    if failed:
        print(f"selftest: {len(failed)} of {len(cases)} case(s) failed")
        return 1
    print(f"selftest: {len(cases)} case(s) ok, directives, OpenBot, dashboard, docker, prepare, onboard, publish, workspace gate and agents checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
