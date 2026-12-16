#!/usr/bin/env python3
"""Read a time window of every local agent's chats, read-only.

The transcript healthcheck must not ask each agent for a report. That request
lands in the agent's main chat, so the request, the result block and the agent's
closing line all show up in the person's chat. This script reads the same chats
from the local store instead: no agent turn runs and no chat is touched.

    fleet_window.py --since 2026-12-09T04:44 [--until 2026-12-10T04:44]
                    [--agent <id>] [--chars 400] [--format text|json] [--db PATH]

Run `scripts/setup.py` once first; it writes the config this script reads.
Every known agent is listed even when it wrote nothing: silence is a finding, so
the text ends with a `silent (...)` line and JSON carries `"silent": true` on an
empty agent. A thinking step (message id containing `:thought:`) is counted on
`thoughts` and is not quoted. An agent with only those steps is not silent.
Agents that share a name carry their id in that line, and a message
whose thread row is gone is reported as unattributable instead of being counted
as silence. The agents table has no creation time, so an agent created after the
window reads as silent for it.

A finished routine that stayed quiet is not silence. An assistant
`routine_quiet_answer` is kept as a `[quiet]` line (`N quiet reply` or
`N quiet replies`). A `routine-run-event:succeeded` row is kept as a `[done]`
line (`N done`) so the run's end is in the same window as its messages.
An agent whose only lines are those is not on the silent list.

A context reset is part of what happened. A system `context-reset` row is a
`[reset]` line and a header count (`N context reset` or `N context resets`).
It is not a user message and it is not silence. Commentary stays out.

Exit codes: 0 ok; 1 a bad argument or an unknown `--agent` id; 2 the chat store
is missing or not configured (run setup); 3 no quoted message and no thinking
step in the window (the silent line still prints).
"""

import argparse
import datetime
import json
import os
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402


def connect(path):
    if not os.path.exists(path):
        print(f"chat store not found: {path}; run python3 scripts/setup.py --db <path> once",
              file=sys.stderr)
        sys.exit(2)
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    return db


def iso_time(value):
    """An ISO time, normalised so the string compare in SQL stays right.

    A typo becomes an argument error (exit 1) instead of an empty window that
    reads as "nobody wrote".
    """
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1]
    try:
        moment = datetime.datetime.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"not an ISO time: {value!r} (write it like 2026-12-09T04:44)")
    if moment.tzinfo is not None:
        moment = moment.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return moment.isoformat()


def now_text():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def agents(db, table):
    out = []
    for row in db.execute(f"select agent_id, agent_json from {table}"):
        try:
            profile = json.loads(row["agent_json"])
        except (ValueError, TypeError):
            profile = {}
        name = profile.get("name")
        if not name:
            name = row["agent_id"]
        # A name is a value, not a label: an int or a line break must not crash
        # the sort or fake a second output line.
        name = " ".join(str(name).split())
        out.append((row["agent_id"], name))
    return out


def messages(db, cfg, since, until):
    sql = f"""
    select t.agent_id, t.thread_id, t.title, m.message_id, m.author,
           m.item_type, m.created_at, m.message_json
    from {cfg['chat_messages_table']} m
    join {cfg['chat_threads_table']} t on t.thread_id = m.thread_id
    where m.created_at >= ? and m.created_at <= ?
    order by m.created_at
    """
    for row in db.execute(sql, (since, until)):
        try:
            body = json.loads(row["message_json"])
        except (ValueError, TypeError):
            continue
        yield row, body


def orphans(db, cfg, since, until):
    """Messages in the window whose thread row is gone: readable, unattributable."""
    sql = f"""
    select count(*) from {cfg['chat_messages_table']} m
    left join {cfg['chat_threads_table']} t on t.thread_id = m.thread_id
    where t.thread_id is null and m.created_at >= ? and m.created_at <= ?
    """
    return db.execute(sql, (since, until)).fetchone()[0]


def clip(text, limit):
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def collect(db, cfg, names, since, until, only=None, chars=400):
    wanted = {only: names[only]} if only else names
    chars = max(1, chars)
    data = {
        agent_id: {"name": name, "threads": {}, "items": [], "thoughts": 0,
                   "silent": True}
        for agent_id, name in wanted.items()
    }
    for row, body in messages(db, cfg, since, until):
        agent_id = row["agent_id"]
        if only and agent_id != only:
            continue
        # Thinking steps stay out of the quoted lines. The count is enough
        # for a later pass to open the store itself; dumping them floods
        # the window and copies private reasoning into a report.
        if ":thought:" in (row["message_id"] or ""):
            bucket = data.setdefault(
                agent_id,
                {"name": names.get(agent_id, agent_id), "threads": {},
                 "items": [], "thoughts": 0, "silent": True},
            )
            bucket["thoughts"] += 1
            bucket["silent"] = False
            continue
        author = row["author"]
        item = row["item_type"] or body.get("itemType") or ""
        if author == "user":
            kind = "routine" if body.get("source") == "routine" else "user"
        elif author == "assistant" and item == "final_answer":
            kind = "agent"
        elif author == "assistant" and item == "routine_quiet_answer":
            # The quiet reply is the run's own record. Dropping it makes a
            # finished routine look unanswered.
            kind = "quiet"
        elif author == "system" and item.startswith("routine-run-event:succeeded"):
            kind = "done"
        elif author == "system" and item == "context-reset":
            # The window is the record of what happened. A cleared chat is
            # that record's break, not something to skip.
            kind = "reset"
        else:
            continue
        text = clip(body.get("text", ""), chars)
        if not text.strip():
            continue
        bucket = data.setdefault(
            agent_id,
            {"name": names.get(agent_id, agent_id), "threads": {}, "items": [],
             "thoughts": 0, "silent": True},
        )
        bucket["silent"] = False
        bucket["threads"].setdefault(row["thread_id"], row["title"])
        bucket["items"].append(
            {"t": row["created_at"], "kind": kind,
             "thread": row["title"], "text": text}
        )
    return data


def render_text(data, since, until, orphaned=0):
    lines = [f"window {since} .. {until}", ""]
    seen = {}
    for bucket in data.values():
        seen[bucket["name"]] = seen.get(bucket["name"], 0) + 1

    def shown(agent_id, bucket):
        name = bucket["name"]
        return f"{name} ({agent_id})" if seen[name] > 1 else name

    quiet = sorted((shown(a, b) for a, b in data.items()
                    if not b["items"] and not b.get("thoughts")),
                   key=str.lower)
    loud = sorted(((a, b) for a, b in data.items()
                   if b["items"] or b.get("thoughts")),
                  key=lambda pair: -(len(pair[1]["items"]) + pair[1].get("thoughts", 0)))
    for agent_id, bucket in loud:
        users = sum(1 for i in bucket["items"] if i["kind"] in ("user", "routine"))
        answers = sum(1 for i in bucket["items"] if i["kind"] == "agent")
        replies = sum(1 for i in bucket["items"] if i["kind"] == "quiet")
        done = sum(1 for i in bucket["items"] if i["kind"] == "done")
        resets = sum(1 for i in bucket["items"] if i["kind"] == "reset")
        head = (f"## {shown(agent_id, bucket)} — {users} user msgs, "
                f"{answers} agent answers, "
                f"{bucket.get('thoughts', 0)} thinking steps")
        if replies:
            head += f", {replies} quiet " + ("reply" if replies == 1 else "replies")
        if done:
            head += f", {done} done"
        if resets:
            word = "reset" if resets == 1 else "resets"
            head += f", {resets} context {word}"
        lines.append(head)
        labels = {"user": "user", "routine": "routine", "agent": "agent",
                  "quiet": "quiet", "done": "done", "reset": "reset"}
        for item in bucket["items"]:
            lines.append(f"{item['t'][:16]} [{labels[item['kind']]}] {item['text']}")
        lines.append("")
    if quiet:
        lines.append(f"silent ({len(quiet)} with no messages in window): "
                     + ", ".join(quiet))
    if orphaned:
        lines.append(f"warning: {orphaned} message(s) in the window have no "
                     "thread row and could not be attributed to an agent; a "
                     "silent name may be incomplete")
    return "\n".join(lines).rstrip() + "\n"


def window_exit(data):
    """3 when the window has no quoted line and no thinking step."""
    if any(bucket["items"] or bucket.get("thoughts") for bucket in data.values()):
        return 0
    return 3


def selftest():
    """A thought-only window is a window. The thought text stays out of it."""
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(
        """
        create table threads (thread_id text, agent_id text, title text);
        create table messages (
            message_id text, thread_id text, author text, item_type text,
            created_at text, message_json text);
        """
    )
    cfg = {
        "chat_messages_table": "messages",
        "chat_threads_table": "threads",
    }
    names = {"agent-a": "A"}
    db.execute(
        "insert into threads values (?, ?, ?)",
        ("thread-a", "agent-a", "main"),
    )
    marker = "thought-text-stays-out"
    db.execute(
        "insert into messages values (?, ?, ?, ?, ?, ?)",
        ("m1:thought:1", "thread-a", "assistant", "thought",
         "2026-12-16T20:40:00",
         json.dumps({"text": marker})),
    )
    db.commit()
    since, until = "2026-12-16T20:00:00", "2026-12-16T21:00:00"
    data = collect(db, cfg, names, since, until)
    text = render_text(data, since, until)
    if data["agent-a"]["thoughts"] != 1 or data["agent-a"]["silent"]:
        print("selftest: a thought-only agent was treated as silent")
        return 1
    if data["agent-a"]["items"]:
        print("selftest: a thinking step was quoted")
        return 1
    if marker in text:
        print("selftest: thinking text leaked into the report")
        return 1
    if window_exit(data) != 0:
        print("selftest: a thought-only window exited as empty")
        return 1
    empty = collect(db, cfg, names, "2026-12-15T20:00:00", "2026-12-15T21:00:00")
    if window_exit(empty) != 3 or not empty["agent-a"]["silent"]:
        print("selftest: an empty window did not exit 3")
        return 1
    print("selftest: 2 case(s) ok")
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ["--selftest"]:
        return selftest()
    ap = config.Parser()
    ap.add_argument("--since", required=True, type=iso_time,
                    help="ISO time, UTC, e.g. 2026-12-09T04:44")
    ap.add_argument("--until", default=None, type=iso_time,
                    help="ISO time, UTC; default now")
    ap.add_argument("--agent", default=None, help="one agent id; default all")
    ap.add_argument("--chars", type=int, default=400,
                    help="truncate each message to this many characters (min 1)")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--db", default=None, help="override the configured store path")
    args = ap.parse_args(argv)

    if args.until and (datetime.datetime.fromisoformat(args.until)
                       < datetime.datetime.fromisoformat(args.since)):
        ap.error("--until is earlier than --since")

    try:
        cfg = config.load()
    except config.ConfigMissing as exc:
        print(f"not configured ({exc}); run scripts/setup.py once")
        sys.exit(2)
    if args.db:
        cfg["chat_db_path"] = os.path.expanduser(args.db)
    if not cfg.get("chat_db_path"):
        print("chat store not configured; run python3 scripts/setup.py --db <path> once")
        sys.exit(2)

    db = connect(cfg["chat_db_path"])
    names = dict(agents(db, cfg["chat_agents_table"]))
    if args.agent and args.agent not in names:
        print(f"unknown agent id: {args.agent}", file=sys.stderr)
        return 1

    until = args.until or now_text()
    data = collect(db, cfg, names, args.since, until, args.agent, args.chars)
    orphaned = orphans(db, cfg, args.since, until)
    if args.format == "json":
        if orphaned:
            print(f"warning: {orphaned} message(s) in the window have no thread "
                  "row and could not be attributed to an agent", file=sys.stderr)
        print(json.dumps(data, ensure_ascii=False, indent=1))
    else:
        print(render_text(data, args.since, until, orphaned))
    return window_exit(data)


if __name__ == "__main__":
    sys.exit(main())
