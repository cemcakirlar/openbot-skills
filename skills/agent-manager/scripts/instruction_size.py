#!/usr/bin/env python3
"""Report an active routine whose live instruction is a pasted procedure.

The routines this skill owns keep a short pointer to a spec file. A long
instruction makes one wake carry every step. This script measures length
only: it does not print the instruction, and it does not edit a routine.
A channel routine in the same store is included when that table exists.

    python3 scripts/instruction_size.py [--db PATH] [--max 1000] [--json] [--check]
    python3 scripts/instruction_size.py --selftest

Exit codes: 0 clean or reported without --check, 1 error or bad usage,
2 setup required or the chat store is unavailable, 3 findings with --check.
"""

import json
import os
import pathlib
import shutil
import sqlite3
import sys
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402

DEFAULT_MAX = 1000
CHANNEL_TABLE = "projection_channel_routines"
FIX = "keep the live instruction a short pointer to a spec file"


class StoreError(Exception):
    """The local OpenBot store is unavailable or lacks a routine table."""


def line_count(text):
    if not text:
        return 0
    return text.count("\n") + (0 if text.endswith("\n") else 1)


def connect(path):
    if not path or not pathlib.Path(path).is_file():
        raise StoreError(
            f"chat store not found: {path or '(unset)'}; run scripts/setup.py --db <path>")
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error as exc:
        raise StoreError(f"cannot open chat store: {exc}") from None
    db.row_factory = sqlite3.Row
    return db


def table_names(db):
    return {row[0] for row in db.execute(
        "select name from sqlite_master where type='table'")}


def columns(db, table):
    return {row[1] for row in db.execute(f"pragma table_info({table})")}


def agent_names(db, table):
    names = {}
    if table not in table_names(db):
        return names
    for row in db.execute(f"select agent_id, agent_json from {table}"):
        try:
            profile = json.loads(row["agent_json"] or "{}")
        except (ValueError, TypeError):
            profile = {}
        names[row["agent_id"]] = " ".join(str(profile.get("name") or "").split())
    return names


def consider(findings, kind, owner, name, instruction, limit):
    text = instruction or ""
    chars = len(text)
    if chars <= limit:
        return
    findings.append({
        "kind": kind,
        "owner": owner or "unknown",
        "routine": name or "(unnamed)",
        "chars": chars,
        "lines": line_count(text),
        "fix": FIX,
    })


def collect(db, cfg, limit):
    present = table_names(db)
    routines = cfg["chat_routines_table"]
    if routines not in present:
        raise StoreError(f"chat store is missing table: {routines}")
    needed = {"name", "instruction", "active"}
    if not needed <= columns(db, routines):
        raise StoreError(f"{routines} is missing name, instruction or active")
    names = agent_names(db, cfg["chat_agents_table"])
    findings = []
    active = 0
    for row in db.execute(
            f"select agent_id, name, instruction, active from {routines}"):
        if not row["active"]:
            continue
        active += 1
        consider(findings, "agent", names.get(row["agent_id"]),
                 row["name"], row["instruction"], limit)
    if (CHANNEL_TABLE in present
            and needed <= columns(db, CHANNEL_TABLE)):
        for row in db.execute(
                f"select name, instruction, active from {CHANNEL_TABLE}"):
            if not row["active"]:
                continue
            active += 1
            consider(findings, "channel", "channel",
                     row["name"], row["instruction"], limit)
    findings.sort(key=lambda item: (-item["chars"], item["owner"], item["routine"]))
    return active, findings


def render(active, findings, limit):
    lines = [f"instruction size: {active} active routine(s), "
             f"{len(findings)} wide (max {limit} characters)"]
    for item in findings:
        lines.append(
            f"wide: {item['owner']} / {item['routine']} [{item['kind']}]: "
            f"{item['chars']} characters, {item['lines']} lines. Fix: {item['fix']}")
    return "\n".join(lines)


def main(argv=None):
    parser = config.Parser(prog="instruction_size.py")
    parser.add_argument("--db", default=None, help="override the configured store path")
    parser.add_argument("--max", type=int, default=DEFAULT_MAX,
                        help=f"character count that still counts as a short pointer "
                             f"(default {DEFAULT_MAX})")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check", action="store_true", help="exit 3 on findings")
    parser.add_argument("--selftest", action="store_true",
                        help="prove the length check on a temporary store")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.max < 1:
        parser.error("--max must be at least 1")

    cfg = config.require()
    if cfg is None:
        return 2
    if args.db:
        cfg["chat_db_path"] = os.path.expanduser(args.db)
    try:
        db = connect(cfg.get("chat_db_path"))
    except StoreError as exc:
        print(f"chat store unavailable: {exc}")
        return 2
    try:
        active, findings = collect(db, cfg, args.max)
    except StoreError as exc:
        print(f"chat store unavailable: {exc}")
        return 2
    finally:
        db.close()

    if args.json:
        print(json.dumps({
            "max_chars": args.max,
            "active": active,
            "findings": findings,
        }, indent=2))
    else:
        print(render(active, findings, args.max))
    if findings and args.check:
        return 3
    return 0


def selftest():
    """A short pointer stays quiet; a pasted procedure is one wide line."""
    base = config.temp_root()
    tmp = base / f"instruction-size-{uuid.uuid4().hex[:8]}"
    tmp.mkdir(parents=True, exist_ok=True)
    os.environ["OPENBOT_SKILLS_HOME"] = str(tmp)
    os.environ.pop("OPENBOT_SKILLS_CONFIG", None)
    os.environ.pop("OPENBOT_SKILLS_STATE", None)
    cases = []

    def expect(label, condition, detail=""):
        cases.append((label, bool(condition), detail))

    try:
        db_path = tmp / "openbot.db"
        db = sqlite3.connect(str(db_path))
        db.execute("create table projection_agents (agent_id text, thread_id text, "
                   "agent_json text)")
        db.execute("create table projection_agent_routines (routine_id text, "
                   "agent_id text, name text, instruction text, active integer)")
        db.execute("create table projection_channel_routines (routine_id text, "
                   "channel_id text, name text, instruction text, active integer)")
        db.execute("insert into projection_agents values (?, ?, ?)",
                   ("agent-a", "thread-a", json.dumps({"name": "A"})))
        db.execute("insert into projection_agent_routines values (?, ?, ?, ?, ?)",
                   ("r-short", "agent-a", "short-pointer", "Read the spec.", 1))
        db.execute("insert into projection_agent_routines values (?, ?, ?, ?, ?)",
                   ("r-wide", "agent-a", "pasted-procedure", "x" * 1001, 1))
        db.execute("insert into projection_agent_routines values (?, ?, ?, ?, ?)",
                   ("r-paused", "agent-a", "paused-wide", "y" * 2000, 0))
        db.execute("insert into projection_channel_routines values (?, ?, ?, ?, ?)",
                   ("c-wide", "channel-a", "channel-procedure", "z" * 1200, 1))
        db.commit()
        db.close()
        config.save({"chat_db_path": str(db_path)})

        out, err_code = _capture(["--check"])
        expect("a pasted procedure and a wide channel routine are both wide",
               err_code == 3 and "pasted-procedure" in out
               and "channel-procedure" in out and "1001 characters" in out
               and "1200 characters" in out, out)
        expect("a short pointer and a paused routine stay out of the report",
               "short-pointer" not in out and "paused-wide" not in out, out)
        data_text, json_code = _capture(["--json"])
        data = json.loads(data_text) if data_text.strip().startswith("{") else {}
        names = {item["routine"] for item in data.get("findings", [])}
        expect("JSON lists only the two wide routines",
               json_code == 0 and names == {"pasted-procedure", "channel-procedure"}
               and data.get("active") == 3, data_text)
        missing_out, missing_code = _capture(["--db", str(tmp / "missing.db"), "--check"])
        expect("a missing store exits 2",
               missing_code == 2 and "not found" in missing_out, missing_out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    failed = [case for case in cases if not case[1]]
    for label, ok, detail in cases:
        print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": {detail}"))
    if failed:
        print(f"selftest: {len(failed)} of {len(cases)} case(s) failed")
        return 1
    print(f"selftest: {len(cases)} case(s) ok")
    return 0


def _capture(argv):
    import contextlib
    import io
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(argv)
    return out.getvalue(), code


if __name__ == "__main__":
    sys.exit(main())
