#!/usr/bin/env python3
"""Read a time window of every local agent's chats, read-only.

The healthcheck must not ask each agent for a report. That request lands in the
agent's main chat, so the request, the result block and the agent's closing line
all show up in the person's chat. This script reads the same chats from the
local store instead: no agent turn runs and no chat is touched.

    fleet_window.py --since 2026-12-09T04:44 [--until 2026-12-10T04:44]
                    [--agent <id>] [--chars 400] [--format text|json] [--db PATH]

Run `scripts/setup.py` once first; it writes the config this script reads.
Every known agent is listed even when it wrote nothing: silence is a finding, so
the text ends with a `silent (...)` line and JSON carries `"silent": true` on an
empty agent. Exit codes: 0 ok, 2 store missing or not configured, 3 no messages
at all in the window (the silent line is still printed).
"""

import argparse
import json
import os
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402


def connect(path):
    if not os.path.exists(path):
        sys.exit(f"store not found: {path}")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    return db


def agents(db, table):
    out = []
    for row in db.execute(f"select agent_id, agent_json from {table}"):
        try:
            profile = json.loads(row["agent_json"])
        except (ValueError, TypeError):
            profile = {}
        out.append((row["agent_id"], profile.get("name") or row["agent_id"]))
    return out


def messages(db, cfg, since, until):
    sql = f"""
    select t.agent_id, t.thread_id, t.title, m.author, m.item_type,
           m.created_at, m.message_json
    from {cfg['messages_table']} m
    join {cfg['threads_table']} t on t.thread_id = m.thread_id
    where m.created_at >= ? and m.created_at <= ?
    order by m.created_at
    """
    for row in db.execute(sql, (since, until)):
        try:
            body = json.loads(row["message_json"])
        except (ValueError, TypeError):
            continue
        yield row, body


def clip(text, limit):
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def collect(db, cfg, since, until, only=None, chars=400):
    names = dict(agents(db, cfg["agents_table"]))
    wanted = {only: names.get(only, only)} if only else names
    data = {
        agent_id: {"name": name, "threads": {}, "items": [], "silent": True}
        for agent_id, name in wanted.items()
    }
    for row, body in messages(db, cfg, since, until):
        agent_id = row["agent_id"]
        if only and agent_id != only:
            continue
        author = row["author"]
        item = row["item_type"] or body.get("itemType") or ""
        if author == "user":
            kind = "routine" if body.get("source") == "routine" else "user"
        elif author == "assistant" and item == "final_answer":
            kind = "agent"
        else:
            continue
        text = clip(body.get("text", ""), chars)
        if not text:
            continue
        bucket = data.setdefault(
            agent_id,
            {"name": names.get(agent_id, agent_id), "threads": {}, "items": [],
             "silent": True},
        )
        bucket["silent"] = False
        bucket["threads"].setdefault(row["thread_id"], row["title"])
        bucket["items"].append(
            {"t": row["created_at"], "kind": kind,
             "thread": row["title"], "text": text}
        )
    return data


def render_text(data, since, until):
    lines = [f"window {since} .. {until}", ""]
    quiet = sorted((b["name"] for b in data.values() if not b["items"]),
                   key=str.lower)
    for bucket in sorted((b for b in data.values() if b["items"]),
                         key=lambda b: -len(b["items"])):
        users = sum(1 for i in bucket["items"] if i["kind"] != "agent")
        lines.append(f"## {bucket['name']} — {users} user msgs, "
                     f"{len(bucket['items']) - users} agent answers")
        for item in bucket["items"]:
            who = "user" if item["kind"] == "user" else (
                "routine" if item["kind"] == "routine" else "agent")
            lines.append(f"{item['t'][:16]} [{who}] {item['text']}")
        lines.append("")
    if quiet:
        lines.append(f"silent ({len(quiet)} with no messages in window): "
                     + ", ".join(quiet))
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True, help="ISO time, UTC, e.g. 2026-12-09T04:44")
    ap.add_argument("--until", default=None, help="ISO time, UTC; default now")
    ap.add_argument("--agent", default=None, help="one agent id; default all")
    ap.add_argument("--chars", type=int, default=400)
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--db", default=None, help="override the configured store path")
    args = ap.parse_args(argv)

    try:
        cfg = config.load()
    except config.ConfigMissing as exc:
        print(f"not configured ({exc}); run scripts/setup.py once")
        sys.exit(2)
    if args.db:
        cfg["db_path"] = os.path.expanduser(args.db)

    db = connect(cfg["db_path"])
    until = args.until or "9999"
    data = collect(db, cfg, args.since, until, args.agent, args.chars)
    print(json.dumps(data, ensure_ascii=False, indent=1) if args.format == "json"
          else render_text(data, args.since, until))
    if not any(bucket["items"] for bucket in data.values()):
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
