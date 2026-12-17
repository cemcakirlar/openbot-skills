#!/usr/bin/env python3
"""Read routine runs and mark a clock wake that was stored as a person.

Read-only. The run row already says scheduled or webhook. A user message in the
next two minutes whose text is the same length as the instruction is the same
wake stored as a person. The script prints the name, kind, status and time. It
does not print the instruction or the message.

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
MATCH_WINDOW = datetime.timedelta(seconds=120)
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
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    if len(text) == 16:
        text += ":00+00:00"
    elif "+" not in text and not text.endswith("Z"):
        text += "+00:00"
    try:
        parsed = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.timezone.utc)
    return parsed.astimezone(datetime.timezone.utc)


def tables(db):
    return {row[0] for row in db.execute(
        "select name from sqlite_master where type='table'")}


def fetch_runs(db, present, table, since_text):
    if table not in present:
        return []
    rows = []
    for row in db.execute(
            f"select routine_name, status, run_kind, created_at, "
            f"length(instruction) as instruction_chars from {table} "
            "where created_at >= ? order by created_at",
            (since_text,)):
        rows.append({
            "name": row["routine_name"] or "",
            "status": row["status"] or "",
            "kind": row["run_kind"] or "",
            "at": row["created_at"] or "",
            "instruction_chars": int(row["instruction_chars"] or 0),
        })
    return rows


def fetch_messages(db, present, cfg, since_text):
    table = cfg["chat_messages_table"]
    if table not in present:
        raise StoreError(f"chat store is missing table(s): {table}")
    found = []
    for row in db.execute(
            f"select created_at, message_json from {table} "
            "where created_at >= ? and author = 'user' "
            "and message_id not like '%:thought:%'",
            (since_text,)):
        try:
            body = json.loads(row["message_json"] or "{}")
        except (TypeError, ValueError):
            body = {}
        if not isinstance(body, dict):
            body = {}
        source = str(body.get("source") or "user")
        text = body.get("text")
        length = len(text) if isinstance(text, str) else 0
        found.append((row["created_at"] or "", source, length))
    return found


def count_webhooks(db, present):
    total = 0
    for table in (CHANNEL_WEBHOOKS, AGENT_WEBHOOKS):
        if table not in present:
            continue
        total += db.execute(f"select count(*) from {table}").fetchone()[0]
    return total


def marked(runs, messages, scope):
    out = []
    for run in runs:
        started = parse_time(run["at"])
        hit = False
        if started is not None and run["instruction_chars"] > 0:
            for created, source, length in messages:
                moment = parse_time(created)
                if moment is None or source != "user":
                    continue
                delta = moment - started
                if datetime.timedelta(0) <= delta <= MATCH_WINDOW and length == run["instruction_chars"]:
                    hit = True
                    break
        item = {
            "scope": scope,
            "name": run["name"],
            "kind": run["kind"],
            "status": run["status"],
            "at": run["at"],
            "stored_as_user": hit,
        }
        out.append(item)
    return out


def collect(cfg, since_text):
    try:
        db = sqlite3.connect(f"file:{store_path(cfg)}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error as exc:
        raise StoreError(f"cannot open chat store: {exc}") from None
    db.row_factory = sqlite3.Row
    try:
        present = tables(db)
        messages = fetch_messages(db, present, cfg, since_text)
        runs = marked(fetch_runs(db, present, CHANNEL_RUNS, since_text), messages, "channel")
        runs += marked(fetch_runs(db, present, AGENT_RUNS, since_text), messages, "agent")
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
    if parse_time(args.since) is None:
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
        report = collect(cfg, args.since.strip())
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


def _build(db_path):
    db = sqlite3.connect(db_path)
    db.executescript(
        """
        create table projection_thread_messages (
            message_id text, thread_id text, author text,
            created_at text, message_json text);
        create table projection_channel_routine_runs (
            routine_name text, status text, run_kind text,
            created_at text, instruction text);
        create table projection_routine_runs (
            routine_name text, status text, run_kind text,
            created_at text, instruction text);
        create table projection_channel_routine_webhooks (routine_id text);
        create table projection_routine_webhooks (routine_id text);
        """
    )
    clock = json.dumps({"source": "user", "text": MARKER})
    person = json.dumps({"source": "user", "text": "hi"})
    db.execute(
        "insert into projection_channel_routine_runs values (?,?,?,?,?)",
        ("clock-tour", "succeeded", "scheduled", "2026-12-16T20:40:00.000Z", MARKER))
    db.execute(
        "insert into projection_routine_runs values (?,?,?,?,?)",
        ("other-job", "succeeded", "scheduled", "2026-12-16T21:40:00.000Z", "other words"))
    db.execute(
        "insert into projection_thread_messages values (?,?,?,?,?)",
        ("m1", "t1", "user", "2026-12-16T20:40:20.000Z", clock))
    db.execute(
        "insert into projection_thread_messages values (?,?,?,?,?)",
        ("m2", "t1", "user", "2026-12-16T21:45:00.000Z", person))
    db.commit()
    db.close()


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
        _build(db_path)
        code, out = _capture(["--since", "2026-12-16T20:40", "--json", "--check"])
        report = json.loads(out) if out.strip().startswith("{") else {}
        names = [item.get("name") for item in report.get("runs", [])]
        if not (code == 3 and report.get("stored_as_user") == 1
                and report.get("channel_runs") == 1 and report.get("agent_runs") == 1
                and report.get("webhook_routes") == 0
                and names == ["clock-tour", "other-job"]
                and report["runs"][0]["stored_as_user"] is True
                and report["runs"][1]["stored_as_user"] is False
                and MARKER not in out):
            failed.append(("match", code, out))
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
    print("selftest: 3 case(s) ok")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        sys.exit(selftest())
    sys.exit(main())
