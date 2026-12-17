#!/usr/bin/env python3
"""Read routine runs and mark a clock wake that was stored as a person.

Read-only. Only a scheduled or webhook run counts; a manual run and a test
run do not. A user message in the next three minutes whose text is the
instruction, apart from one trailing newline, is that wake stored as a
person. One message marks one run. The script prints the name, kind, status
and time. It does not print the instruction or the message.

    python3 scripts/routine_runs.py --since 2026-12-16T20:40 [--json] [--check]

Exit codes: 0 reported, 1 bad usage, 2 setup required or chat store unavailable,
3 a run was stored as a person, with --check.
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
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402

CHANNEL_RUNS = "projection_channel_routine_runs"
AGENT_RUNS = "projection_routine_runs"
CHANNEL_WEBHOOKS = "projection_channel_routine_webhooks"
AGENT_WEBHOOKS = "projection_routine_webhooks"
MATCH_WINDOW = datetime.timedelta(seconds=180)
MARKER = "PHRASE_DO_NOT_PRINT"


class StoreError(Exception):
    """The local OpenBot store is unavailable."""


def store_path(cfg):
    path = cfg.get("chat_db_path") or ""
    if not path:
        raise StoreError("chat store is not configured; run scripts/setup.py --db <path>")
    if not pathlib.Path(path).is_file():
        raise StoreError(
            f"chat store not found: {path}; run scripts/setup.py --db <path>")
    return path


def parse_time(value):
    text = (value or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    if "T" not in text and " " in text:
        text = text.replace(" ", "T", 1)
    if len(text) == 16:
        text += ":00"
    if "+" not in text[10:] and "-" not in text[10:]:
        text += "+00:00"
    try:
        parsed = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.timezone.utc)
    return parsed.astimezone(datetime.timezone.utc)


def same_text(instruction, message):
    left = (instruction or "").rstrip("\n")
    right = (message or "").rstrip("\n")
    return bool(left) and left == right


def is_clock(kind, source):
    kind = (kind or "").strip().lower()
    source = (source or "").strip().lower()
    if kind == "manual" or source == "test":
        return False
    return kind in ("", "scheduled", "webhook") or source == "webhook"


def tables(db):
    return {row[0] for row in db.execute(
        "select name from sqlite_master where type='table'")}


def columns(db, table):
    return {row[1] for row in db.execute(f"pragma table_info({table})")}


def fetch_runs(db, present, table, since_dt):
    if table not in present:
        return []
    cols = columns(db, table)
    kind_sql = "run_kind" if "run_kind" in cols else "''"
    source_sql = "run_source" if "run_source" in cols else "''"
    rows = []
    for row in db.execute(
            f"select routine_name, status, {kind_sql} as run_kind, "
            f"{source_sql} as run_source, created_at, instruction from {table} "
            "order by created_at"):
        started = parse_time(row["created_at"] or "")
        if started is None or started < since_dt:
            continue
        if not is_clock(row["run_kind"], row["run_source"]):
            continue
        rows.append({
            "name": row["routine_name"] or "",
            "status": row["status"] or "",
            "kind": row["run_kind"] or "",
            "at": row["created_at"] or "",
            "started": started,
            "instruction": row["instruction"] or "",
        })
    return rows


def fetch_messages(db, present, cfg, since_dt):
    table = cfg["chat_messages_table"]
    if table not in present:
        raise StoreError(f"chat store is missing table(s): {table}")
    found = []
    for row in db.execute(
            f"select created_at, message_json from {table} "
            "where author = 'user' and message_id not like '%:thought:%'"):
        moment = parse_time(row["created_at"] or "")
        if moment is None or moment < since_dt:
            continue
        try:
            body = json.loads(row["message_json"] or "{}")
        except (TypeError, ValueError):
            body = {}
        if not isinstance(body, dict):
            body = {}
        source = str(body.get("source") or "user")
        text = body.get("text")
        found.append((moment, source, text if isinstance(text, str) else ""))
    return found


def count_webhooks(db, present):
    total = 0
    for table in (CHANNEL_WEBHOOKS, AGENT_WEBHOOKS):
        if table not in present:
            continue
        total += db.execute(f"select count(*) from {table}").fetchone()[0]
    return total


def marked(runs, messages):
    candidates = []
    for index, run in enumerate(runs):
        for message_index, (moment, source, text) in enumerate(messages):
            if source != "user":
                continue
            delta = moment - run["started"]
            if datetime.timedelta(0) <= delta <= MATCH_WINDOW and same_text(run["instruction"], text):
                candidates.append((delta, index, message_index))
    candidates.sort()
    taken_runs = set()
    taken_messages = set()
    hits = set()
    for _delta, index, message_index in candidates:
        if index in taken_runs or message_index in taken_messages:
            continue
        taken_runs.add(index)
        taken_messages.add(message_index)
        hits.add(index)
    out = []
    for index, run in enumerate(runs):
        out.append({
            "scope": run["scope"],
            "name": run["name"],
            "kind": run["kind"],
            "status": run["status"],
            "at": run["at"],
            "stored_as_user": index in hits,
        })
    return out


def collect(cfg, since_dt, since_text):
    try:
        db = sqlite3.connect(f"file:{store_path(cfg)}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error as exc:
        raise StoreError(f"cannot open chat store: {exc}") from None
    db.row_factory = sqlite3.Row
    try:
        present = tables(db)
        messages = fetch_messages(db, present, cfg, since_dt)
        runs = []
        for scope, table in (("channel", CHANNEL_RUNS), ("agent", AGENT_RUNS)):
            for run in fetch_runs(db, present, table, since_dt):
                run["scope"] = scope
                runs.append(run)
        runs = marked(runs, messages)
        webhooks = count_webhooks(db, present)
    except sqlite3.Error as exc:
        raise StoreError(f"chat store query failed: {exc}") from None
    finally:
        db.close()
    runs.sort(key=lambda item: item["at"])
    return {
        "since": since_text,
        "channel_runs": sum(1 for item in runs if item["scope"] == "channel"),
        "agent_runs": sum(1 for item in runs if item["scope"] == "agent"),
        "webhook_routes": webhooks,
        "stored_as_user": sum(1 for item in runs if item["stored_as_user"]),
        "runs": runs,
    }


def render(report):
    lines = [
        "routine runs: {channel_runs} channel, {agent_runs} agent, "
        "{webhook_routes} webhook routes, {stored_as_user} stored as user".format(**report)
    ]
    for item in report["runs"]:
        tail = " stored-as-user" if item["stored_as_user"] else ""
        lines.append(
            f"{item['kind']} {item['name']} [{item['scope']}] {item['status']} {item['at']}{tail}")
    return "\n".join(lines)


def main(argv=None):
    parser = config.Parser()
    parser.add_argument("--db", default=None, help="override the configured store path")
    parser.add_argument("--since", required=True, help="UTC start, 2026-12-16T20:40")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check", action="store_true",
                        help="exit 3 when a run was stored as a person")
    args = parser.parse_args(argv)
    since_dt = parse_time(args.since)
    if since_dt is None:
        print(f"bad --since {args.since}; use 2026-12-16T20:40")
        return 1
    try:
        cfg = config.load()
    except config.ConfigMissing as exc:
        print(f"not configured ({exc}); run scripts/setup.py once")
        return 2
    if args.db:
        cfg["chat_db_path"] = os.path.expanduser(args.db)
    try:
        report = collect(cfg, since_dt, args.since.strip())
    except StoreError as exc:
        print(f"chat store unavailable: {exc}")
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render(report))
    if args.check and report["stored_as_user"]:
        return 3
    return 0


def _capture(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(argv)
    return code, buf.getvalue()


def _open(db_path):
    if db_path.exists():
        db_path.unlink()
    db = sqlite3.connect(db_path)
    db.executescript(
        """
        create table projection_thread_messages (
            message_id text, thread_id text, author text,
            created_at text, message_json text);
        create table projection_channel_routine_runs (
            routine_name text, status text, run_kind text,
            created_at text, instruction text, run_source text);
        create table projection_routine_runs (
            routine_name text, status text, run_kind text,
            created_at text, instruction text, run_source text);
        create table projection_channel_routine_webhooks (routine_id text);
        create table projection_routine_webhooks (routine_id text);
        """
    )
    return db


def _run(db, table, name, at, instruction, kind="scheduled", source=None):
    db.execute(
        f"insert into {table} values (?,?,?,?,?,?)",
        (name, "succeeded", kind, at, instruction, source))


def _message(db, mid, thread, at, text, source="user"):
    db.execute(
        "insert into projection_thread_messages values (?,?,?,?,?)",
        (mid, thread, "user", at, json.dumps({"source": source, "text": text})))


def _report(out):
    return json.loads(out) if out.strip().startswith("{") else {}


def selftest():
    token = uuid.uuid4().hex[:8]
    folder = config.temp_root() / f"routine-runs-{token}"
    folder.mkdir(parents=True)
    db_path = folder / "chat.db"
    cfg_path = folder / "config.json"
    cfg_path.write_text(json.dumps({"chat_db_path": str(db_path)}), encoding="utf-8")
    old = os.environ.get("OPENBOT_SKILLS_CONFIG")
    os.environ["OPENBOT_SKILLS_CONFIG"] = str(cfg_path)
    failed = []
    try:
        db = _open(db_path)
        _run(db, CHANNEL_RUNS, "clock-tour", "2026-12-16T20:40:00.000Z", MARKER)
        _run(db, AGENT_RUNS, "other-job", "2026-12-16T21:40:00.000Z", "other words")
        _message(db, "m1", "t1", "2026-12-16T20:40:20.000Z", MARKER)
        _message(db, "m2", "t1", "2026-12-16T21:45:00.000Z", "hi")
        db.commit()
        db.close()
        forms = (
            "2026-12-16T20:40",
            "2026-12-16T20:40Z",
            "2026-12-16 20:40",
            "2026-12-16T23:40+03:00",
        )
        for form in forms:
            code, out = _capture(["--since", form, "--json", "--check"])
            report = _report(out)
            names = [item.get("name") for item in report.get("runs", [])]
            if not (code == 3 and report.get("stored_as_user") == 1
                    and report.get("channel_runs") == 1 and report.get("agent_runs") == 1
                    and names == ["clock-tour", "other-job"]
                    and report["runs"][0]["stored_as_user"] is True
                    and report["runs"][1]["stored_as_user"] is False
                    and MARKER not in out):
                failed.append((f"since {form}", code, out))

        db = _open(db_path)
        _run(db, CHANNEL_RUNS, "gece", "2026-12-17T02:00:00.000Z", "A" * 20)
        _message(db, "person", "other-thread", "2026-12-17T02:00:30.000Z", "B" * 20)
        _run(db, CHANNEL_RUNS, "routine-a", "2026-12-17T02:10:00.000Z", "ALPHA")
        _run(db, CHANNEL_RUNS, "routine-b", "2026-12-17T02:10:00.000Z", "BRAVO")
        _message(db, "one", "t-a", "2026-12-17T02:10:10.000Z", "ALPHA")
        db.commit()
        db.close()
        code, out = _capture(["--since", "2026-12-17T01:59", "--json", "--check"])
        report = _report(out)
        flags = {item["name"]: item["stored_as_user"] for item in report.get("runs", [])}
        if not (code == 3 and flags == {"gece": False, "routine-a": True, "routine-b": False}
                and "ALPHA" not in out and "BRAVO" not in out):
            failed.append(("text", code, out))

        db = _open(db_path)
        _run(db, CHANNEL_RUNS, "late", "2026-12-17T03:00:00.000Z", "D" * 8)
        _message(db, "late-msg", "t-late", "2026-12-17T03:02:01.000Z", "D" * 8)
        _run(db, CHANNEL_RUNS, "newline", "2026-12-17T04:00:00.000Z", "E" * 8)
        _message(db, "nl-msg", "t-nl", "2026-12-17T04:00:15.000Z", ("E" * 8) + "\n")
        db.commit()
        db.close()
        code, out = _capture(["--since", "2026-12-17T02:59", "--json", "--check"])
        report = _report(out)
        flags = {item["name"]: item["stored_as_user"] for item in report.get("runs", [])}
        if not (code == 3 and flags == {"late": True, "newline": True}):
            failed.append(("late", code, out))

        db = _open(db_path)
        _run(db, AGENT_RUNS, "manual-job", "2026-12-17T06:00:00.000Z", "manual-instr", kind="manual")
        _message(db, "manual-msg", "t-m", "2026-12-17T06:00:05.000Z", "manual-instr")
        _run(db, AGENT_RUNS, "test-job", "2026-12-17T06:01:00.000Z", "test-instr", source="test")
        _run(db, AGENT_RUNS, "hook-job", "2026-12-17T06:02:00.000Z", "hook-instr", source="webhook")
        db.commit()
        db.close()
        code, out = _capture(["--since", "2026-12-17T05:59", "--json", "--check"])
        report = _report(out)
        names = [item.get("name") for item in report.get("runs", [])]
        if not (code == 0 and report.get("agent_runs") == 1 and names == ["hook-job"]
                and report.get("stored_as_user") == 0):
            failed.append(("kinds", code, out))

        code, out = _capture(["--db", str(folder / "missing.db"), "--since", "2026-12-16T20:40"])
        if not (code == 2 and "not found" in out):
            failed.append(("missing", code, out))
        code, out = _capture(["--since", "noon"])
        if not (code == 1 and "bad --since" in out):
            failed.append(("since", code, out))
    finally:
        if old is None:
            os.environ.pop("OPENBOT_SKILLS_CONFIG", None)
        else:
            os.environ["OPENBOT_SKILLS_CONFIG"] = old
        shutil.rmtree(folder, ignore_errors=True)
    if failed:
        for name, code, out in failed:
            print(f"fail {name} exit {code}: {out}")
        return 1
    print("selftest: 7 case(s) ok")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        sys.exit(selftest())
    sys.exit(main())
