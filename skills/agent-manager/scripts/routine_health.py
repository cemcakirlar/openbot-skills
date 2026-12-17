#!/usr/bin/env python3
"""Read the fleet's routines from the local OpenBot store and flag routine waste.

Read-only and deterministic. The fleet audit runs this before its report so the
model translates findings instead of guessing schedules or counts. It reports
six kinds of finding:

- too_frequent: an active schedule that runs more often than hourly (>24/day);
- long_chat: an agent's main chat is already long; one finding names every active
  routine that shares it;
- no_quiet_case: an active instruction never says to stay quiet when nothing
  changed;
- paused_long: a routine paused for 30 days or more;
- duplicate: two active routines share a name or an instruction;
- no_trigger: an active routine has neither a schedule nor a webhook.

    python3 scripts/routine_health.py [--db PATH] [--long-chat 500] [--json] [--check]

Exit codes: 0 reported clean or reported findings without --check, 1 error or
bad usage, 2 setup required or chat store unavailable, 3 findings with --check.
"""

import argparse
import collections
import datetime
import json
import os
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402

DEFAULT_LONG_CHAT = 500
PAUSED_DAYS = 30
MAX_DAILY_RUNS = 24.0
QUIET_SIGNALS = (
    "routine_no_update",
    "no message",
    "no notification",
    "send nothing",
    "do not send",
    "don't send",
    "without sending",
    "stay quiet",
    "silent",
    "mesaj gönderme",
    "bildirim gönderme",
    "sessiz kal",
    "hiçbir şey yoksa",
)


class StoreError(Exception):
    """The local OpenBot store is unavailable or lacks a routine table."""


def store_path(cfg):
    path = cfg.get("chat_db_path") or ""
    if not path:
        raise StoreError("chat store is not configured; run scripts/setup.py --db <path>")
    if not pathlib.Path(path).is_file():
        raise StoreError(
            f"chat store not found: {path}; run scripts/setup.py --db <path>")
    return path


def connect(cfg):
    db = sqlite3.connect(f"file:{store_path(cfg)}?mode=ro", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    return db


def load_snapshot(cfg, with_chat_counts=True):
    """Return (agents, routines, triggers, webhooks) from the local store."""
    try:
        db = connect(cfg)
    except sqlite3.Error as exc:
        raise StoreError(f"cannot open chat store: {exc}") from None
    try:
        tables = {row[0] for row in db.execute(
            "select name from sqlite_master where type='table'")}
        needed = [
            cfg["chat_agents_table"],
            cfg["chat_threads_table"],
            cfg["chat_messages_table"],
            cfg["chat_routines_table"],
            cfg["chat_routine_triggers_table"],
            cfg["chat_routine_webhooks_table"],
        ]
        missing = [name for name in needed if name not in tables]
        if missing:
            raise StoreError("chat store is missing table(s): " + ", ".join(missing))

        agents = {}
        for row in db.execute(
                f"select agent_id, thread_id, agent_json from {cfg['chat_agents_table']}"):
            try:
                profile = json.loads(row["agent_json"])
            except (ValueError, TypeError):
                profile = {}
            name = " ".join(str(profile.get("name") or row["agent_id"]).split())
            messages = 0
            if with_chat_counts and row["thread_id"]:
                messages = db.execute(
                    f"select count(*) from {cfg['chat_messages_table']} "
                    "where thread_id = ?", (row["thread_id"],)).fetchone()[0]
            agents[row["agent_id"]] = {
                "agent_id": row["agent_id"],
                "name": name,
                "thread_id": row["thread_id"],
                "main_messages": messages,
            }

        routines = []
        for row in db.execute(
                f"select routine_id, agent_id, name, instruction, active, timezone, "
                f"created_at, updated_at, check_script from {cfg['chat_routines_table']} "
                "order by name, agent_id"):
            routines.append({
                "routine_id": row["routine_id"],
                "agent_id": row["agent_id"],
                "name": row["name"] or "",
                "instruction": row["instruction"] or "",
                "active": bool(row["active"]),
                "timezone": row["timezone"] or "",
                "created_at": row["created_at"] or "",
                "updated_at": row["updated_at"] or "",
                "check_script": row["check_script"] or "",
            })

        triggers = collections.defaultdict(list)
        for row in db.execute(
                f"select routine_id, schedule_json, next_run_at "
                f"from {cfg['chat_routine_triggers_table']}"):
            try:
                schedule = json.loads(row["schedule_json"]) if row["schedule_json"] else None
            except (TypeError, ValueError):
                schedule = None
            triggers[row["routine_id"]].append({
                "schedule": schedule,
                "next_run_at": row["next_run_at"] or "",
            })

        webhooks = collections.defaultdict(list)
        for row in db.execute(
                f"select routine_id, event_type "
                f"from {cfg['chat_routine_webhooks_table']}"):
            webhooks[row["routine_id"]].append(row["event_type"] or "event")
    except sqlite3.Error as exc:
        raise StoreError(f"chat store query failed: {exc}") from None
    finally:
        db.close()
    return agents, routines, triggers, webhooks


def numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def schedule_summary(schedule):
    if not isinstance(schedule, dict):
        return "unreadable schedule"
    kind = schedule.get("kind")
    if kind == "hourly":
        minute = schedule.get("minute")
        return f"every hour at :{int(minute):02d}" if isinstance(minute, int) else "hourly"
    if kind in ("daily", "weekdays"):
        return f"{kind} at {schedule.get('time', '?')}"
    if kind == "weekly":
        return f"weekly on day {schedule.get('weekday', '?')} at {schedule.get('time', '?')}"
    if kind == "monthly":
        return f"monthly on day {schedule.get('day', '?')} at {schedule.get('time', '?')}"
    if kind == "interval":
        return f"every {schedule.get('amount', '?')} {schedule.get('unit', '?')}"
    if kind == "once":
        return f"once on {schedule.get('date', '?')} at {schedule.get('time', '?')}"
    if kind == "custom":
        return f"cron {schedule.get('expression', '?')}"
    if kind == "advanced":
        return "advanced schedule " + json.dumps(schedule, sort_keys=True)
    return f"{kind or 'unknown'} schedule"


def _cron_values(field, low, high):
    values = set()
    for part in field.split(","):
        step = 1
        base = part
        if "/" in part:
            base, step_text = part.split("/", 1)
            step = int(step_text)
            if step <= 0:
                raise ValueError("step must be positive")
        if base == "*":
            start, end = low, high
        elif "-" in base:
            start_text, end_text = base.split("-", 1)
            start, end = int(start_text), int(end_text)
        else:
            start = end = int(base)
        if start < low or end > high or start > end:
            raise ValueError("field out of range")
        values.update(range(start, end + 1, step))
    return sorted(values)


def _cron_runs_per_day(expression):
    fields = (expression or "").split()
    if len(fields) != 5:
        return None
    try:
        minutes = _cron_values(fields[0], 0, 59)
        hours = _cron_values(fields[1], 0, 23)
    except (ValueError, TypeError):
        return None
    if not minutes or not hours:
        return None
    return float(len(minutes) * len(hours))


def runs_per_day(schedule):
    """Estimated runs on an active day, or None when the shape is not known."""
    if not isinstance(schedule, dict):
        return None
    kind = schedule.get("kind")
    if kind == "hourly":
        return 24.0
    if kind == "daily":
        return 1.0
    if kind == "weekdays":
        return 5.0 / 7.0
    if kind == "weekly":
        return 1.0 / 7.0
    if kind == "monthly":
        return 1.0 / 30.0
    if kind == "once":
        return 0.0
    if kind == "interval":
        amount = schedule.get("amount")
        unit = schedule.get("unit")
        if not numeric(amount) or amount <= 0:
            return None
        minutes = {"minutes": amount, "hours": amount * 60,
                   "days": amount * 1440}.get(unit)
        return 1440.0 / minutes if minutes else None
    if kind == "advanced":
        time_selection = schedule.get("time")
        if not isinstance(time_selection, dict):
            return None
        if time_selection.get("kind") == "at-time":
            return 1.0
        if time_selection.get("kind") == "every":
            amount = time_selection.get("amount")
            unit = time_selection.get("unit")
            if not numeric(amount) or amount <= 0:
                return None
            minutes = {"minutes": amount, "hours": amount * 60}.get(unit)
            return 1440.0 / minutes if minutes else None
        return None
    if kind == "custom":
        return _cron_runs_per_day(schedule.get("expression"))
    return None


def has_quiet_case(routine):
    text = (routine.get("instruction") or "").lower()
    return any(signal in text for signal in QUIET_SIGNALS)


def age_in_days(text):
    if not text:
        return None
    try:
        stamp = text[:-1] if text.endswith(("Z", "z")) else text
        moment = datetime.datetime.fromisoformat(stamp)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    delta = datetime.datetime.now(datetime.timezone.utc) - moment
    return max(0.0, delta.total_seconds() / 86400.0)


def normalized(text):
    return " ".join((text or "").split()).lower()


def finding(agent, routine, flag, detail, fix):
    return {
        "agent_id": routine["agent_id"],
        "agent": agent["name"],
        "routine_id": routine["routine_id"],
        "routine": routine["name"],
        "flag": flag,
        "detail": detail,
        "fix": fix,
    }


def fold_same_flag(findings):
    """Report one line when several routines of one agent share a flag.

    The fleet audit used to ask the model to group those copies. Two findings
    for the same routine stay separate: one routine can have two fast schedules.
    """
    grouped = collections.OrderedDict()
    for item in findings:
        grouped.setdefault((item["agent_id"], item["flag"]), []).append(item)
    folded = []
    for group in grouped.values():
        by_routine = collections.OrderedDict()
        for item in group:
            by_routine.setdefault(item["routine_id"], []).append(item)
        if len(by_routine) < 2:
            folded.extend(group)
            continue
        # The shared line uses the first finding of each routine. A second
        # finding of one of those routines, such as a second fast schedule,
        # stays its own line.
        representatives = [items[0] for items in by_routine.values()]
        extras = [item for items in by_routine.values() for item in items[1:]]
        first = representatives[0]
        names = [item["routine"] for item in representatives]
        n = len(names)
        word = "routine" if n == 1 else "routines"
        fixes = list(dict.fromkeys(item["fix"] for item in representatives))
        details = list(dict.fromkeys(item["detail"] for item in representatives))
        if len(details) == 1:
            detail = (f"{n} active {word} ({', '.join(names)}): {details[0]}")
        else:
            detail = "; ".join(
                f"{item['routine']}: {item['detail']}" for item in representatives)
        fix = fixes[0] if len(fixes) == 1 else " | ".join(fixes)
        if first["flag"] == "long_chat":
            fix = "give these routines their own short-chat agent"
        folded.append({
            "agent_id": first["agent_id"],
            "agent": first["agent"],
            "routine_id": "",
            "routine": f"{n} {word}",
            "flag": first["flag"],
            "detail": detail,
            "fix": fix,
        })
        folded.extend(extras)
    return folded


def analyse(snapshot, long_chat=DEFAULT_LONG_CHAT):
    agents, routines, triggers, webhooks = snapshot
    findings = []
    rows = []

    for routine in routines:
        agent = agents.get(routine["agent_id"], {
            "agent_id": routine["agent_id"],
            "name": routine["agent_id"],
            "main_messages": 0,
        })
        routine_triggers = triggers.get(routine["routine_id"], [])
        routine_webhooks = webhooks.get(routine["routine_id"], [])
        schedules = [item.get("schedule") for item in routine_triggers
                     if isinstance(item.get("schedule"), dict)]
        quiet = has_quiet_case(routine)
        rows.append({
            "agent": agent["name"],
            "routine": routine["name"],
            "active": routine["active"],
            "schedules": [schedule_summary(schedule) for schedule in schedules],
            "webhooks": list(routine_webhooks),
            "quiet_case": quiet,
            "main_messages": agent["main_messages"],
        })

        if routine["active"]:
            for schedule in schedules:
                rate = runs_per_day(schedule)
                if rate is not None and rate > MAX_DAILY_RUNS + 1e-9:
                    findings.append(finding(
                        agent, routine, "too_frequent",
                        f"{schedule_summary(schedule)} runs about {rate:g} times a day",
                        "slow it to hourly or a few set times, or use a webhook trigger"))
            if not routine_triggers and not routine_webhooks:
                findings.append(finding(
                    agent, routine, "no_trigger",
                    "active routine has no schedule or webhook trigger",
                    "add a schedule or webhook, or delete the routine"))
            if agent["main_messages"] >= long_chat:
                findings.append(finding(
                    agent, routine, "long_chat",
                    f"agent's main chat has {agent['main_messages']} messages",
                    "move this standing routine to its own agent with a short chat"))
            if not quiet:
                findings.append(finding(
                    agent, routine, "no_quiet_case",
                    "instruction never says to stay quiet when nothing changed",
                    "add: when nothing needs reporting, call routine_no_update and send no message"))
        else:
            days = age_in_days(routine.get("updated_at") or routine.get("created_at"))
            if days is not None and days >= PAUSED_DAYS:
                findings.append(finding(
                    agent, routine, "paused_long",
                    f"paused for {int(days)} days",
                    "delete it or set it active again"))

    active = [routine for routine in routines if routine["active"]]
    duplicate_reasons = collections.defaultdict(list)
    for key, group in _groups(active, lambda routine: normalized(routine["name"])).items():
        if not key or len(group) < 2:
            continue
        for routine in group:
            others = [f"{_agent_name(agents, item['agent_id'])}/{item['name']}"
                      for item in group if item["routine_id"] != routine["routine_id"]]
            duplicate_reasons[routine["routine_id"]].append(
                "same name as " + ", ".join(others))
    for key, group in _groups(active, lambda routine: normalized(routine["instruction"])).items():
        if not key or len(group) < 2:
            continue
        for routine in group:
            others = [f"{_agent_name(agents, item['agent_id'])}/{item['name']}"
                      for item in group if item["routine_id"] != routine["routine_id"]]
            duplicate_reasons[routine["routine_id"]].append(
                "same instruction as " + ", ".join(others))
    for routine in active:
        reasons = duplicate_reasons.get(routine["routine_id"])
        if not reasons:
            continue
        agent = agents.get(routine["agent_id"], {
            "agent_id": routine["agent_id"], "name": routine["agent_id"],
            "main_messages": 0,
        })
        findings.append(finding(
            agent, routine, "duplicate", "; ".join(dict.fromkeys(reasons)),
            "keep one routine or give each a distinct job and name"))

    return fold_same_flag(findings), rows


def _groups(items, key):
    grouped = collections.defaultdict(list)
    for item in items:
        grouped[key(item)].append(item)
    return grouped


def _agent_name(agents, agent_id):
    return agents.get(agent_id, {}).get("name") or agent_id


def render_text(findings, rows, active_count, long_chat):
    lines = [f"routine health: {len(rows)} routine(s), {active_count} active, "
             f"{len(findings)} finding(s); long-chat threshold {long_chat} messages"]
    for item in findings:
        lines.append(
            f"finding: {item['agent']} / {item['routine']} [{item['flag']}]: "
            f"{item['detail']}. Fix: {item['fix']}")
    return "\n".join(lines)


def main(argv=None):
    parser = config.Parser()
    parser.add_argument("--db", default=None, help="override the configured store path")
    parser.add_argument("--long-chat", type=int, default=DEFAULT_LONG_CHAT,
                        help=f"main-chat message count that counts as long "
                             f"(default {DEFAULT_LONG_CHAT})")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check", action="store_true", help="exit 3 on findings")
    args = parser.parse_args(argv)
    if args.long_chat < 1:
        parser.error("--long-chat must be at least 1")

    try:
        cfg = config.load()
    except config.ConfigMissing as exc:
        print(f"not configured ({exc}); run scripts/setup.py once")
        return 2
    if args.db:
        cfg["chat_db_path"] = os.path.expanduser(args.db)

    try:
        snapshot = load_snapshot(cfg)
    except StoreError as exc:
        print(f"chat store unavailable: {exc}")
        return 2

    findings, rows = analyse(snapshot, args.long_chat)
    active_count = sum(1 for row in rows if row["active"])
    if args.json:
        print(json.dumps({
            "routines": len(rows),
            "active": active_count,
            "long_chat_threshold": args.long_chat,
            "findings": findings,
            "rows": rows,
        }, indent=2))
    else:
        print(render_text(findings, rows, active_count, args.long_chat))
    if findings and args.check:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
