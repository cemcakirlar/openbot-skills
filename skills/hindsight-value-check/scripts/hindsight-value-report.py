#!/usr/bin/env python3
"""Deterministic Hindsight usage, memory stock, token-cost and recall-quality report.

Read-only: queries the local Hindsight HTTP API, the OpenBot SQLite store and
the local provider session logs. It never asks a model to judge anything and
writes nothing to Hindsight. Golden recall probes issue read-only recall
requests that cost 0 LLM tokens.

Usage:
  python3 scripts/hindsight-value-report.py [--since 7d|ISO-UTC] [--period 7d]
      [--golden PATH] [--state PATH] [--skip-golden] [--json]

Host values come from <Shared>/openbot-config/skills/hindsight-value-check/config.json:
hindsight_url, host_record, openbot_db, opencode_db and grok_sessions.
HINDSIGHT_BASE_URL, OPENBOT_DB, OPENCODE_DB and GROK_SESSIONS override them for a
single command; OPENBOT_CONFIG_DIR overrides the recorded OpenBot data folder for
one run. When host_record names this host's host.json and its paths.openbot_config
is set, openbot.db is read from that folder instead of the old default.
The curated golden questions live in the same skill data folder as
golden-questions.json; the probe accounting state is state/golden-probes.json
there. Both stay outside the installed skill folder.

The default run executes the fixed golden question set sequentially (about two
minutes for 20 questions); use --skip-golden for a cost-only snapshot.

Exit 0 report printed; 2 setup or golden questions missing (run scripts/setup.py,
then create the golden questions); 1 Hindsight API or session source failed, bad
golden file or bad input.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import glob
import json
import os
import re
import shutil
import sqlite3
import sys
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import config  # noqa: E402

BASE = ""
OPENBOT_DB = ""
OPENCODE_DB = ""
GROK_SESSIONS = ""


def get_json(path: str) -> dict:
    with urllib.request.urlopen(BASE + path, timeout=15) as resp:
        return json.load(resp)


def post_json(path: str, body: dict, timeout: int = 60) -> dict:
    request = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        return json.load(resp)


def parse_since(value: str) -> dt.datetime:
    m = re.fullmatch(r"(\d+)([hd])", value)
    if m:
        now = dt.datetime.now(dt.timezone.utc)
        return now - dt.timedelta(hours=int(m.group(1))) if m.group(2) == "h" else now - dt.timedelta(days=int(m.group(1)))
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def parse_utc(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def open_ro(path: str) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def agent_names_and_sessions() -> tuple[dict[str, str], dict[str, str]]:
    conn = open_ro(OPENBOT_DB)
    names: dict[str, str] = {}
    for agent_id, payload in conn.execute("select agent_id, agent_json from projection_agents"):
        try:
            names[agent_id] = json.loads(payload).get("name") or agent_id
        except Exception:
            names[agent_id] = agent_id
    sessions: dict[str, str] = {}
    for external_id, thread_id in conn.execute(
        "select external_session_id, thread_id from projection_provider_sessions"
    ):
        m = re.match(r"openbot-thread-(agent-[0-9a-f-]{36})", thread_id or "")
        if m and external_id:
            sessions[external_id] = names.get(m.group(1), m.group(1))
    conn.close()
    return names, sessions


def opencode_sessions(names: dict[str, str]) -> dict[str, str]:
    if not os.path.exists(OPENCODE_DB):
        return {}
    conn = open_ro(OPENCODE_DB)
    result = {}
    for sid, directory in conn.execute("select id, directory from session_v2"):
        if directory:
            agent_id = directory.rstrip("/").split("/")[-1]
            result[sid] = names.get(agent_id, agent_id)
    conn.close()
    return result


def runtime_calls(since: dt.datetime, names: dict[str, str], sessions: dict[str, str]):
    calls: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    sources = {"opencode": 0, "grok": 0}
    since_ms = int(since.timestamp() * 1000)
    # OpenCode: Hindsight MCP calls appear inside execute tool code.
    if os.path.exists(OPENCODE_DB):
        conn = open_ro(OPENCODE_DB)
        dir_to_agent = opencode_sessions(names)
        pat = re.compile(r"tools\.hindsight\.(\w+)\s*\(")
        for sid, data in conn.execute(
            "select session_id, data from session_part where type='tool' and time_created>=?", (since_ms,)
        ):
            try:
                part = json.loads(data)
            except Exception:
                continue
            if part.get("name") != "execute":
                continue
            code = (part.get("state") or {}).get("input", {}).get("code", "")
            found = pat.findall(code)
            if not found:
                continue
            agent = dir_to_agent.get(sid, "unknown")
            sources["opencode"] += len(found)
            for method in found:
                calls[agent][method] += 1
        conn.close()
    # Grok: completed MCP tool updates with server_name hindsight.
    seen = set()
    for path in glob.glob(os.path.join(GROK_SESSIONS, "*", "*", "updates.jsonl")):
        sid = os.path.basename(os.path.dirname(path))
        agent = sessions.get(sid)
        if not agent:
            continue
        if os.path.getmtime(path) < since.timestamp():
            continue
        try:
            lines = Path(path).read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        for line in lines:
            if '"MCP"' not in line:
                continue
            try:
                event = json.loads(line)
            except Exception:
                continue
            update = event.get("params", {}).get("update", {})
            if update.get("sessionUpdate") != "tool_call_update":
                continue
            out = update.get("rawOutput") or {}
            if out.get("type") != "MCP" or out.get("server_name") != "hindsight":
                continue
            key = (sid, update.get("toolCallId"))
            if key in seen:
                continue
            seen.add(key)
            calls[agent][out.get("tool_name") or "unknown"] += 1
            sources["grok"] += 1
    return calls, sources


def collect(since: dt.datetime, period: str, probe_entries: list[dict] | None = None) -> dict:
    banks = get_json("/v1/default/banks").get("banks", [])
    names, sessions = agent_names_and_sessions()
    prefix_to_name = {name.lower(): name for name in set(names.values())}
    report = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "period": period, "banks": []}
    for bank in sorted(banks, key=lambda b: b["bank_id"]):
        bid = bank["bank_id"]
        prefix = bid.split("@")[0]
        stats = get_json(f"/v1/default/banks/{bid}/stats")
        llm = get_json(f"/v1/default/banks/{bid}/llm-requests/stats?" + urllib.parse.urlencode({"period": period, "split_by": "operation"}))
        models_raw = get_json(f"/v1/default/banks/{bid}/mental-models")
        models = []
        for item in models_raw.get("items", []):
            mid = item.get("id")
            try:
                detail = get_json(f"/v1/default/banks/{bid}/mental-models/{mid}")
            except Exception:
                detail = item
            models.append({
                "id": mid,
                "name": detail.get("name"),
                "chars": len(detail.get("content") or ""),
                "is_stale": bool(detail.get("is_stale")),
                "last_refreshed_at": detail.get("last_refreshed_at"),
            })
        directives = get_json(f"/v1/default/banks/{bid}/directives")
        dir_items = directives.get("directives") or directives.get("items") or [] if isinstance(directives, dict) else directives
        tokens = {"input": 0, "output": 0, "cached": 0, "thoughts": 0, "total": 0}
        calls = 0
        errors = 0
        series: dict[str, dict] = {}
        for bucket in llm.get("buckets", []):
            for key, value in (bucket.get("tokens") or {}).items():
                tokens[key] = tokens.get(key, 0) + value
            calls += bucket.get("total", 0)
            errors += (bucket.get("statuses") or {}).get("error", 0)
            for op, sv in (bucket.get("series") or {}).items():
                row = series.setdefault(op, {"calls": 0, "tokens": 0, "errors": 0, "duration_ms": 0})
                for key in row:
                    row[key] += sv.get(key, 0)
        by_type = stats.get("nodes_by_fact_type") or {}
        source_facts = by_type.get("world", 0) + by_type.get("experience", 0)
        report["banks"].append({
            "bank_id": bid,
            "agent": prefix_to_name.get(prefix, prefix),
            "facts": stats.get("total_nodes", 0),
            "source_facts": source_facts,
            "observations": by_type.get("observation", 0),
            "world": by_type.get("world", 0),
            "experience": by_type.get("experience", 0),
            "documents": stats.get("total_documents", 0),
            "links": stats.get("total_links", 0),
            "operations": stats.get("operations_by_status") or {},
            "failed_operations": stats.get("failed_operations", 0),
            "failed_consolidation": stats.get("failed_consolidation", 0),
            "last_write_at": bank.get("last_write_at"),
            "mental_models": models,
            "directives": len(dir_items or []),
            "llm_calls": calls,
            "llm_errors": errors,
            "tokens": tokens,
            "by_operation": series,
        })
    calls, sources = runtime_calls(since, names, sessions)
    report["runtime_calls"] = {agent: dict(counter) for agent, counter in sorted(calls.items())}
    report["runtime_sources"] = sources
    report["since"] = since.isoformat(timespec="seconds")
    report["openbot_agents"] = sorted(set(names.values()))
    excluded_total = 0
    if probe_entries:
        try:
            period_start = parse_since(period)
        except Exception:
            period_start = None
        for entry in probe_entries:
            when = parse_utc(entry.get("time"))
            if when is None or (period_start is not None and when < period_start):
                continue
            for bank_id, count in (entry.get("by_bank") or {}).items():
                for bank in report["banks"]:
                    if bank["bank_id"] == bank_id:
                        bank["llm_calls"] = max(0, bank["llm_calls"] - int(count))
                        recall_row = bank["by_operation"].get("recall")
                        if recall_row:
                            recall_row["calls"] = max(0, recall_row.get("calls", 0) - int(count))
                        excluded_total += int(count)
                        break
    report["golden_probes_excluded"] = excluded_total
    return report


def recall_call_counts(bank_ids: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for bank_id in bank_ids:
        try:
            stats = get_json(
                f"/v1/default/banks/{bank_id}/llm-requests/stats?"
                + urllib.parse.urlencode({"period": "7d", "split_by": "operation"})
            )
            total = 0
            for bucket in stats.get("buckets", []):
                total += int(((bucket.get("series") or {}).get("recall") or {}).get("calls", 0))
            counts[bank_id] = total
        except Exception:
            counts[bank_id] = 0
    return counts


def load_probe_entries(state_path: Path) -> list[dict]:
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def record_probe_entry(entry: dict, state_path: Path) -> None:
    entries = load_probe_entries(state_path)
    entries.append(entry)
    entries = entries[-400:]
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# --- Recall quality: golden questions and stale-memory audit -----------------

def fetch_all_memories(bank_id: str) -> list[dict]:
    items: list[dict] = []
    offset = 0
    limit = 500
    while True:
        query = urllib.parse.urlencode({"limit": limit, "offset": offset})
        data = get_json(f"/v1/default/banks/{bank_id}/memories/list?{query}")
        page = data.get("items") or []
        items.extend(page)
        total = data.get("total")
        if not page or len(page) < limit or (isinstance(total, int) and len(items) >= total):
            break
        offset += len(page)
    return items


def parse_json_prefix(text: str):
    try:
        return json.loads(text)
    except Exception:
        pass
    for index, char in enumerate(text):
        if char in "{[":
            try:
                value, _end = json.JSONDecoder().raw_decode(text, index)
                return value
            except Exception:
                break
    return None


def extract_results(text: str, limit: int = 5) -> list[dict]:
    """Extract the first complete recall result objects from full or truncated output."""
    marker = '"results":['
    index = text.find(marker)
    if index < 0:
        return []
    position = index + len(marker)
    decoder = json.JSONDecoder()
    results: list[dict] = []
    length = len(text)
    while len(results) < limit:
        while position < length and text[position] in " \n\r\t,":
            position += 1
        if position >= length or text[position] == "]":
            break
        try:
            obj, end = decoder.raw_decode(text, position)
        except Exception:
            break
        if isinstance(obj, dict):
            results.append(obj)
        position = end
    return results


def extract_from_content(text: str) -> list[dict]:
    value = parse_json_prefix(text)

    def walk(node):
        if isinstance(node, dict):
            results = node.get("results")
            if isinstance(results, list) and results and isinstance(results[0], dict) and "text" in results[0]:
                return results[:5]
            for child in node.values():
                found = walk(child)
                if found:
                    return found
        elif isinstance(node, list):
            if node and all(isinstance(entry, dict) and "text" in entry for entry in node[: min(len(node), 3)]):
                return node[:5]
            for child in node:
                found = walk(child)
                if found:
                    return found
        elif isinstance(node, str):
            if '"results"' in node or '"text"' in node:
                inner = parse_json_prefix(node)
                if inner is not None:
                    found = walk(inner)
                    if found:
                        return found
                if '"results"' in node:
                    return extract_results(node)
        return None

    if value is not None:
        found = walk(value)
        if found:
            return found
    return extract_results(text)


def run_recall(bank_id: str, query: str, budget: str, max_tokens: int) -> list[dict]:
    response = post_json(
        f"/v1/default/banks/{bank_id}/memories/recall",
        {"query": query, "budget": budget, "max_tokens": max_tokens},
    )
    return response.get("results") or []


def evaluate_golden(golden: dict) -> dict:
    recall_cfg = golden.get("recall") or {}
    budget = recall_cfg.get("budget", "low")
    max_tokens = int(recall_cfg.get("max_tokens", 800))
    top_k = int(recall_cfg.get("top_k", 5))
    result = {"config": {"budget": budget, "max_tokens": max_tokens, "top_k": top_k}, "banks": {}, "summary": {}}
    total_retrieval = total_retrieval_hits = total_freshness = total_freshness_passed = 0
    total_questions = total_hits = total_stale_questions = total_stale_occurrences = 0
    for bank_id, bank_cfg in golden.get("banks", {}).items():
        questions = bank_cfg.get("questions") or []
        stale_claims = []
        for claim in bank_cfg.get("stale_claims") or []:
            item = dict(claim)
            item["_regex"] = re.compile(claim["pattern"], re.I)
            item["_since"] = parse_utc(claim.get("stale_since"))
            stale_claims.append(item)
        memories = fetch_all_memories(bank_id)
        stored_stale = []
        for memory in memories:
            if memory.get("state") != "valid":
                continue
            text = memory.get("text") or ""
            for claim in stale_claims:
                if claim["_regex"].search(text):
                    stored_stale.append({
                        "claim_id": claim["id"],
                        "description": claim["description"],
                        "fact_id": memory.get("id"),
                        "text": text[:200],
                    })
                    break
        evaluated = []
        retrieval_total = retrieval_hits = freshness_total = freshness_passed = 0
        stale_questions = stale_occurrences = 0
        for question in questions:
            kind = question.get("kind", "retrieval")
            results = run_recall(bank_id, question["query"], budget, max_tokens)[:top_k]
            expected_ids = set(question.get("expected_fact_ids") or [])
            patterns = [re.compile(pattern, re.I) for pattern in question.get("match_any") or []]
            hit_rank = None
            matched_fact_id = None
            matched_text = None
            for rank, item in enumerate(results, start=1):
                text = item.get("text") or ""
                if item.get("id") in expected_ids or any(pattern.search(text) for pattern in patterns):
                    hit_rank = rank
                    matched_fact_id = item.get("id")
                    matched_text = text[:240]
                    break
            hit = hit_rank is not None
            stale_hits = []
            for rank, item in enumerate(results, start=1):
                text = item.get("text") or ""
                for claim in stale_claims:
                    if claim["_regex"].search(text):
                        stale_hits.append({
                            "claim_id": claim["id"],
                            "description": claim["description"],
                            "rank": rank,
                            "fact_id": item.get("id"),
                            "text": text[:220],
                        })
                        break
            if kind == "freshness":
                freshness_total += 1
                freshness_passed += 1 if hit else 0
            else:
                retrieval_total += 1
                retrieval_hits += 1 if hit else 0
            if stale_hits:
                stale_questions += 1
                stale_occurrences += len(stale_hits)
            evaluated.append({
                "id": question.get("id"),
                "kind": kind,
                "query": question["query"],
                "expected": question.get("expected"),
                "hit": hit,
                "hit_rank": hit_rank,
                "matched_fact_id": matched_fact_id,
                "matched_text": matched_text,
                "stale_hits": stale_hits,
                "top_results": [
                    {"rank": index, "id": item.get("id"), "type": item.get("type"), "text": (item.get("text") or "")[:220]}
                    for index, item in enumerate(results, start=1)
                ],
            })
        reported = {
            "bank_id": bank_id,
            "questions": evaluated,
            "retrieval_total": retrieval_total,
            "retrieval_hits": retrieval_hits,
            "retrieval_hit_rate": (retrieval_hits / retrieval_total) if retrieval_total else None,
            "freshness_total": freshness_total,
            "freshness_passed": freshness_passed,
            "total": len(evaluated),
            "hits": retrieval_hits + freshness_passed,
            "stale_questions": stale_questions,
            "stale_occurrences": stale_occurrences,
            "stored_stale_facts": len({entry["fact_id"] for entry in stored_stale}),
            "stored_stale_details": stored_stale,
        }
        result["banks"][bank_id] = reported
        total_retrieval += retrieval_total
        total_retrieval_hits += retrieval_hits
        total_freshness += freshness_total
        total_freshness_passed += freshness_passed
        total_questions += len(evaluated)
        total_hits += retrieval_hits + freshness_passed
        total_stale_questions += stale_questions
        total_stale_occurrences += stale_occurrences
    result["summary"] = {
        "questions": total_questions,
        "hits": total_hits,
        "retrieval_total": total_retrieval,
        "retrieval_hits": total_retrieval_hits,
        "retrieval_hit_rate": (total_retrieval_hits / total_retrieval) if total_retrieval else None,
        "freshness_total": total_freshness,
        "freshness_passed": total_freshness_passed,
        "stale_questions": total_stale_questions,
        "stale_occurrences": total_stale_occurrences,
        "stored_stale_facts": sum(bank["stored_stale_facts"] for bank in result["banks"].values()),
    }
    return result


def stale_matches(bank_cfg: dict, results: list[dict], at_time: dt.datetime | None) -> list[dict]:
    matches = []
    claims = []
    for claim in bank_cfg.get("stale_claims") or []:
        item = dict(claim)
        item["_regex"] = re.compile(claim["pattern"], re.I)
        item["_since"] = parse_utc(claim.get("stale_since"))
        claims.append(item)
    for rank, item in enumerate(results[:5], start=1):
        text = item.get("text") or ""
        for claim in claims:
            if at_time is not None and claim["_since"] is not None and at_time < claim["_since"]:
                continue
            if claim["_regex"].search(text):
                matches.append({
                    "claim_id": claim["id"],
                    "description": claim["description"],
                    "truth": claim.get("truth"),
                    "rank": rank,
                    "fact_id": item.get("id"),
                    "text": text[:220],
                })
                break
    return matches


def audit_runtime_recalls(since: dt.datetime, names: dict[str, str], sessions: dict[str, str], golden: dict) -> dict:
    banks_cfg = golden.get("banks") or {}
    details = []
    by_agent: dict[str, dict] = collections.defaultdict(lambda: {"calls": 0, "calls_with_results": 0, "stale_calls": 0, "stale_claim_hits": 0})
    since_ms = int(since.timestamp() * 1000)

    def bank_for(agent: str) -> str:
        prefix = agent.lower()
        for candidate in banks_cfg:
            if candidate.split("@")[0].lower() == prefix:
                return candidate
        return ""

    def record(agent: str, bank: str, when: dt.datetime, query: str, results: list[dict]):
        stats = by_agent[agent]
        stats["calls"] += 1
        if results:
            stats["calls_with_results"] += 1
        matches = stale_matches(banks_cfg.get(bank, {}), results, when) if bank in banks_cfg else []
        if matches:
            stats["stale_calls"] += 1
            stats["stale_claim_hits"] += len(matches)
            details.append({
                "time": when.isoformat(timespec="seconds"),
                "agent": agent,
                "bank": bank,
                "query": query,
                "stale_matches": matches,
            })

    # OpenCode
    if os.path.exists(OPENCODE_DB):
        dir_to_agent = opencode_sessions(names)
        conn = open_ro(OPENCODE_DB)
        pat = re.compile(r"tools\.hindsight\.recall\s*\(")
        for sid, time_created, data in conn.execute(
            "select session_id, time_created, data from session_part where type='tool' and time_created>=? and data like '%tools.hindsight.recall%' order by time_created",
            (since_ms,),
        ):
            try:
                part = json.loads(data)
            except Exception:
                continue
            code = (part.get("state") or {}).get("input", {}).get("code", "")
            occurrences = len(pat.findall(code))
            if not occurrences:
                continue
            agent = dir_to_agent.get(sid, "unknown")
            bank = bank_for(agent)
            content = (part.get("state") or {}).get("content")
            text = "".join(entry.get("text", "") for entry in content if isinstance(entry, dict)) if isinstance(content, list) else ""
            results = extract_from_content(text)
            when = dt.datetime.fromtimestamp(time_created / 1000, dt.timezone.utc)
            qmatch = re.search(r"query\s*:\s*([\"'])(.*?)\1", code, re.S)
            query = qmatch.group(2) if qmatch else "(query not parsed)"
            for _ in range(occurrences):
                record(agent, bank, when, query, results)
        conn.close()

    # Grok
    seen = set()
    for path in glob.glob(os.path.join(GROK_SESSIONS, "*", "*", "updates.jsonl")):
        sid = os.path.basename(os.path.dirname(path))
        agent = sessions.get(sid)
        if not agent:
            continue
        if os.path.getmtime(path) < since.timestamp():
            continue
        try:
            lines = Path(path).read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        calls: dict[str, dict] = {}
        for line in lines:
            if '"MCP"' not in line and '"tool_call"' not in line:
                continue
            try:
                event = json.loads(line)
            except Exception:
                continue
            update = event.get("params", {}).get("update", {})
            session_update = update.get("sessionUpdate")
            if session_update == "tool_call":
                raw = update.get("rawInput") or {}
                if "recall" in str(raw).lower():
                    calls[update.get("toolCallId")] = raw
                continue
            if session_update != "tool_call_update":
                continue
            out = update.get("rawOutput") or {}
            if out.get("type") != "MCP" or out.get("server_name") != "hindsight" or out.get("tool_name") != "recall":
                continue
            key = (sid, update.get("toolCallId"))
            if key in seen:
                continue
            seen.add(key)
            raw_time = event.get("timestamp")
            if isinstance(raw_time, (int, float)):
                when = dt.datetime.fromtimestamp(raw_time / 1000 if raw_time > 1e12 else raw_time, dt.timezone.utc)
            else:
                when = dt.datetime.fromtimestamp(os.path.getmtime(path), dt.timezone.utc)
            if when < since:
                continue
            output = out.get("output")
            text = output.get("OkayOutput") if isinstance(output, dict) else ""
            results = extract_results(text if isinstance(text, str) else "")
            raw = calls.get(update.get("toolCallId")) or {}
            query = "(query not parsed)"
            if isinstance(raw, dict):
                tool_input = raw.get("tool_input")
                if isinstance(tool_input, dict):
                    query = tool_input.get("query") or query
                elif raw.get("query"):
                    query = raw.get("query")
            bank = bank_for(agent)
            record(agent, bank, when, str(query), results)

    total_calls = sum(stat["calls"] for stat in by_agent.values())
    total_with_results = sum(stat["calls_with_results"] for stat in by_agent.values())
    total_stale_calls = sum(stat["stale_calls"] for stat in by_agent.values())
    total_hits = sum(stat["stale_claim_hits"] for stat in by_agent.values())
    return {
        "since": since.isoformat(timespec="seconds"),
        "calls_audited": total_calls,
        "calls_with_results": total_with_results,
        "stale_calls": total_stale_calls,
        "stale_claim_hits": total_hits,
        "by_agent": dict(sorted(by_agent.items())),
        "details": details,
    }


READ_METHODS = {"recall", "reflect", "search", "search_mental_models", "search_pages", "list_memories", "list_banks", "get_bank", "get_bank_stats"}
WRITE_METHODS = {"retain", "sync_retain", "update_memory", "invalidate_memory"}


def render(report: dict) -> str:
    lines = []
    lines.append("# Hindsight value report")
    lines.append("")
    lines.append(f"Generated: {report['generated_at']} · token window: {report['period']} · runtime calls since: {report['since']}")
    lines.append("")
    lines.append("This report measures adoption, memory stock, token cost, and golden-question recall quality with a curated stale-claim audit. It does not prove outcome benefit: whether an agent used a memory to make a better decision still needs a baseline.")
    lines.append("")
    lines.append("## Scorecard")
    lines.append("")
    lines.append("| Agent | Bank | Facts | Source / derived | Docs | Mental models | Directives | Actual Hindsight calls | Tokens |")
    lines.append("|---|---|---:|---:|---:|---|---:|---:|---:|")
    total_facts = total_tokens = total_calls = 0
    for b in report["banks"]:
        call_counts = report["runtime_calls"].get(b["agent"], {})
        n_calls = sum(call_counts.values())
        mm = b["mental_models"]
        mm_text = f"{len(mm)} ({sum(1 for m in mm if m['chars'] > 0)} filled)" if mm else "0"
        lines.append(
            f"| {b['agent']} | `{b['bank_id']}` | {b['facts']} | {b['source_facts']} / {b['observations']} | {b['documents']} | {mm_text} | {b['directives']} | {n_calls} | {b['tokens']['total']:,} |"
        )
        total_facts += b["facts"]
        total_tokens += b["tokens"]["total"]
        total_calls += n_calls
    lines.append(f"| **Total** | {len(report['banks'])} banks | **{total_facts}** | | | | | **{total_calls}** | **{total_tokens:,}** |")
    lines.append("")
    lines.append("## Where the tokens went")
    lines.append("")
    lines.append("| Agent | LLM calls | Errors | Input | Output | Cached input | Refresh models | Retain | Consolidation | Recall (rerank) |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    agg: dict[str, int] = collections.Counter()
    for b in report["banks"]:
        ops = b["by_operation"]
        def op(name: str) -> int:
            return (ops.get(name) or {}).get("tokens", 0)
        refresh = op("refresh_mental_model") + op("dry_run_refresh_mental_model")
        retain = op("retain")
        cons = op("consolidation")
        recall = op("recall") + op("reflect")
        lines.append(
            f"| {b['agent']} | {b['llm_calls']} | {b['llm_errors']} | {b['tokens']['input']:,} | {b['tokens']['output']:,} | {b['tokens']['cached']:,} | {refresh:,} | {retain:,} | {cons:,} | {recall:,} |"
        )
        agg["calls"] += b["llm_calls"]; agg["errors"] += b["llm_errors"]
        agg["refresh"] += refresh; agg["retain"] += retain; agg["cons"] += cons; agg["recall"] += recall
        agg["input"] += b["tokens"]["input"]; agg["output"] += b["tokens"]["output"]; agg["cached"] += b["tokens"]["cached"]; agg["total"] += b["tokens"]["total"]; agg["thoughts"] += b["tokens"]["thoughts"]
    lines.append(
        f"| **Total** | **{agg['calls']}** | **{agg['errors']}** | **{agg['input']:,}** | **{agg['output']:,}** | **{agg['cached']:,}** | **{agg['refresh']:,}** | **{agg['retain']:,}** | **{agg['cons']:,}** | **{agg['recall']:,}** |"
    )
    lines.append("")
    if report.get("golden_probes_excluded"):
        lines.append(f"Excluded {report['golden_probes_excluded']} zero-token recall calls counted by Hindsight from this report's golden probes.")
        lines.append("")
    operation_total = agg["refresh"] + agg["retain"] + agg["cons"]
    if operation_total:
        lines.append(
            f"Share of operation-traced tokens: refresh models {agg['refresh']/operation_total*100:.1f}%, retain {agg['retain']/operation_total*100:.1f}%, consolidation {agg['cons']/operation_total*100:.1f}%. Operation traces include reasoning tokens ({agg['thoughts']:,} across active banks) and do not add up exactly to total tokens."
        )
        lines.append("")
    lines.append("## Actual agent tool calls")
    lines.append("")
    lines.append("Counted from local provider session logs (OpenCode execute code and Grok MCP tool updates), deduplicated by tool call id where available. Admin and setup calls are included.")
    lines.append("")
    lines.append("| Agent | Total | Read / lookup | Write / correct | Method breakdown |")
    lines.append("|---|---:|---:|---:|---|")
    for agent in sorted(report["runtime_calls"]):
        counts = report["runtime_calls"][agent]
        reads = sum(v for k, v in counts.items() if k in READ_METHODS)
        writes = sum(v for k, v in counts.items() if k in WRITE_METHODS)
        breakdown = ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
        lines.append(f"| {agent} | {sum(counts.values())} | {reads} | {writes} | {breakdown} |")
    lines.append("")
    quality = report.get("quality")
    if quality:
        golden = quality.get("golden") or {}
        summary = golden.get("summary") or {}
        runtime = quality.get("runtime_audit") or {}
        golden_name = Path(quality.get("golden_file") or "hindsight-golden-questions.json").name
        lines.append("## Recall quality (golden questions)")
        lines.append("")
        lines.append(f"Fixed set: `{golden_name}` (the host's curated golden question file). Retrieval questions have an answer already in the bank; freshness questions expect a current live fact. Each query is sent to Hindsight recall; a hit is the expected answer appearing in the top 5. A stale hit is a known superseded claim in the top 5. Golden probes are read-only recall requests costing 0 LLM tokens; the cost table above was read before this run's probes.")
        lines.append("")
        lines.append("| Agent | Retrieval hits @5 | Freshness passed | All hits @5 | Questions with stale claim in top 5 | Stale claim occurrences | Stored stale facts still valid |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|")
        for bank_id, bank in golden.get("banks", {}).items():
            agent = next((b["agent"] for b in report["banks"] if b["bank_id"] == bank_id), bank_id)
            retrieval = f"{bank['retrieval_hits']}/{bank['retrieval_total']}"
            rate = bank.get("retrieval_hit_rate")
            if rate is not None:
                retrieval += f" ({rate*100:.1f}%)"
            freshness = f"{bank['freshness_passed']}/{bank['freshness_total']}"
            lines.append(
                f"| {agent} | {retrieval} | {freshness} | {bank['hits']}/{bank['total']} | {bank['stale_questions']}/{bank['total']} | {bank['stale_occurrences']} | {bank['stored_stale_facts']} |"
            )
        retrieval_rate = summary.get("retrieval_hit_rate")
        retrieval_text = f"{summary.get('retrieval_hits', 0)}/{summary.get('retrieval_total', 0)}"
        if retrieval_rate is not None:
            retrieval_text += f" ({retrieval_rate*100:.1f}%)"
        lines.append(
            f"| **Total** | **{retrieval_text}** | **{summary.get('freshness_passed', 0)}/{summary.get('freshness_total', 0)}** | **{summary.get('hits', 0)}/{summary.get('questions', 0)}** | **{summary.get('stale_questions', 0)}/{summary.get('questions', 0)}** | **{summary.get('stale_occurrences', 0)}** | **{summary.get('stored_stale_facts', 0)}** |"
        )
        lines.append("")
        lines.append("Per-question result (top 5, budget `" + str(golden.get("config", {}).get("budget", "low")) + "`):")
        lines.append("")
        lines.append("| ID | Agent | Kind | Query | Hit @5 | Rank | Stale in top 5 |")
        lines.append("|---|---|---|---|---:|---:|---|")
        for bank_id, bank in golden.get("banks", {}).items():
            agent = next((b["agent"] for b in report["banks"] if b["bank_id"] == bank_id), bank_id)
            for q in bank["questions"]:
                stale_ids = ", ".join(sorted({hit["claim_id"] for hit in q["stale_hits"]})) or "-"
                lines.append(
                    f"| {q['id']} | {agent} | {q['kind']} | {q['query']} | {'yes' if q['hit'] else 'no'} | {q['hit_rank'] or '-'} | {stale_ids} |"
                )
        lines.append("")
        flagged = []
        for bank_id, bank in golden.get("banks", {}).items():
            agent = next((b["agent"] for b in report["banks"] if b["bank_id"] == bank_id), bank_id)
            for q in bank["questions"]:
                if not q["hit"] or q["stale_hits"]:
                    flagged.append((agent, q))
        if flagged:
            lines.append("Questions that missed or surfaced a stale claim:")
            lines.append("")
            for agent, q in flagged:
                if q["hit"]:
                    outcome = f"hit at rank {q['hit_rank']}"
                else:
                    outcome = "miss"
                lines.append(f"- **{q['id']} ({agent}, {q['kind']}, {outcome})**: {q['query']} Expected: {q['expected']}.")
                for hit in q["stale_hits"]:
                    lines.append(f"  - stale {hit['claim_id']} at rank {hit['rank']} (`{str(hit['fact_id'])[:8]}`): {hit['description']} - {hit['text']}")
                if not q["hit"] and q["top_results"]:
                    top = q["top_results"][0]
                    lines.append(f"  - top result (`{str(top.get('id'))[:8]}`): {top.get('text')}")
            lines.append("")
        else:
            lines.append("No golden question missed or surfaced a known stale claim.")
            lines.append("")
        lines.append("### Runtime recall audit")
        lines.append("")
        lines.append(
            f"Audited {runtime.get('calls_audited', 0)} actual agent recall calls since {runtime.get('since')}; {runtime.get('calls_with_results', 0)} produced parseable top-5 results. A stale-memory error is a call whose top 5 contains a known superseded claim whose `stale_since` time is at or before the call time."
        )
        lines.append("")
        lines.append("| Agent | Recall calls audited | With parseable results | Stale-memory error calls | Stale claim occurrences |")
        lines.append("|---|---:|---:|---:|---:|")
        for agent, stats in (runtime.get("by_agent") or {}).items():
            lines.append(f"| {agent} | {stats['calls']} | {stats['calls_with_results']} | {stats['stale_calls']} | {stats['stale_claim_hits']} |")
        lines.append(
            f"| **Total** | **{runtime.get('calls_audited', 0)}** | **{runtime.get('calls_with_results', 0)}** | **{runtime.get('stale_calls', 0)}** | **{runtime.get('stale_claim_hits', 0)}** |"
        )
        lines.append("")
        if runtime.get("details"):
            lines.append("Stale-memory errors in actual recalls:")
            lines.append("")
            for detail in runtime["details"]:
                lines.append(f"- **{detail['time']} {detail['agent']}**: query `{detail['query']}`")
                for hit in detail["stale_matches"]:
                    lines.append(
                        f"  - {hit['claim_id']} at rank {hit['rank']} (`{str(hit['fact_id'])[:8]}`): {hit['description']} - {hit['text']}"
                    )
            lines.append("")
        else:
            lines.append("No actual recall call returned a known stale claim in its top 5.")
            lines.append("")
        lines.append(f"Stale-claim inventory is curated in `{golden_name}`, not inferred automatically. Stored stale facts and runtime matches use the same inventory; counts are a lower bound on stale information in the banks.")
        lines.append("")
    lines.append("## Mental models and bank health")
    lines.append("")
    for b in report["banks"]:
        if b["facts"] == 0 and not b["mental_models"]:
            continue
        mm = "; ".join(f"{m['name']}: {m['chars']:,} chars, stale={m['is_stale']}, refreshed={m['last_refreshed_at']}" for m in b["mental_models"])
        ops = b["operations"]
        lines.append(f"- **{b['agent']}**: {mm or 'no mental models'}. Operations: {ops}; failed ops: {b['failed_operations']}; failed consolidation: {b['failed_consolidation']}.")
    lines.append("")
    lines.append("## What this does not measure")
    lines.append("")
    lines.append("- Whether an agent actually used a recalled fact in its reply, or made a better decision because of it.")
    lines.append("- Whether Hindsight saved the owner time, avoided a repeated question, or prevented a repeated mistake compared with a no-Hindsight baseline.")
    lines.append("- Whether stored memories are correct beyond the curated stale-claim inventory. Retrieval hit@5 shows the expected answer was available and ranked; it does not prove an agent relied on it correctly.")
    lines.append("")
    lines.append("For outcome benefit, compare the same tasks with recall enabled and disabled on a copy, and track owner corrections and repeated questions per week alongside the golden score.")
    lines.append("")
    return "\n".join(lines)


def selftest() -> int:
    """Prove host-record lookup and fallback without a live OpenBot store."""
    base = config.temp_root() / f"selftest-{uuid.uuid4().hex[:8]}"
    base.mkdir(parents=True, exist_ok=True)
    cases = []
    try:
        recorded_dir = base / "recorded-openbot"
        recorded_dir.mkdir()
        (recorded_dir / "openbot.db").write_bytes(b"")
        old_db = base / "old-openbot" / "openbot.db"
        old_db.parent.mkdir()
        old_db.write_bytes(b"")
        record = base / "host.json"
        record.write_text(json.dumps({
            "schema": 3, "host": "demo-host", "os": "linux", "runtime": "native",
            "paths": {"openbot_config": str(recorded_dir)},
        }), encoding="utf-8")
        saved_env = os.environ.pop("OPENBOT_CONFIG_DIR", None)
        try:
            from_record = config.openbot_db_path({
                "host_record": str(record), "openbot_db": str(old_db)})
            cases.append(("host record drives openbot_db",
                          from_record == str(recorded_dir / "openbot.db"), from_record))
            fallback = config.openbot_db_path({"host_record": "", "openbot_db": str(old_db)})
            cases.append(("missing record keeps the configured openbot_db",
                          fallback == str(old_db), fallback))
            missing_file = config.openbot_db_path({
                "host_record": str(base / "missing.json"), "openbot_db": str(old_db)})
            cases.append(("missing record file falls back",
                          missing_file == str(old_db), missing_file))
            os.environ["OPENBOT_CONFIG_DIR"] = str(recorded_dir)
            overridden = config.openbot_db_path({
                "host_record": str(record), "openbot_db": str(old_db)})
            cases.append(("OPENBOT_CONFIG_DIR overrides the record for one run",
                          overridden == str(recorded_dir / "openbot.db"), overridden))
        finally:
            os.environ.pop("OPENBOT_CONFIG_DIR", None)
            if saved_env is not None:
                os.environ["OPENBOT_CONFIG_DIR"] = saved_env
    finally:
        shutil.rmtree(base, ignore_errors=True)
    failed = [case for case in cases if not case[1]]
    for label, ok, detail in cases:
        print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": {detail}"))
    if failed:
        print(f"selftest: {len(failed)} of {len(cases)} case(s) failed")
        return 1
    print(f"selftest: {len(cases)} case(s) ok, host record and fallback")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="7d", help="runtime log window: 7d, 24h or ISO UTC timestamp")
    ap.add_argument("--period", default="7d", help="Hindsight LLM stats period, e.g. 7d or 30d")
    ap.add_argument("--golden", default=None, help="path to a golden question set JSON (default: host golden file)")
    ap.add_argument("--state", default=None, help="path to the golden-probe accounting state file")
    ap.add_argument("--skip-golden", action="store_true", help="skip golden recall probes and runtime recall audit")
    ap.add_argument("--json", action="store_true", help="print JSON instead of markdown")
    ap.add_argument("--selftest", action="store_true",
                    help="prove host-record lookup and fallback on a temporary folder")
    args = ap.parse_args()
    if args.selftest:
        return selftest()

    global BASE, OPENBOT_DB, OPENCODE_DB, GROK_SESSIONS
    try:
        values = config.load()
        skill_root = config.skill_root()
        state_dir = config.state_dir()
    except config.ConfigMissing as exc:
        print(
            f"hindsight-value-report: {exc}. Run: python3 scripts/setup.py",
            file=sys.stderr,
        )
        return 2
    try:
        BASE = (os.environ.get("HINDSIGHT_BASE_URL") or str(values["hindsight_url"])).rstrip("/")
        OPENBOT_DB = os.path.expanduser(os.environ.get("OPENBOT_DB") or config.openbot_db_path(values))
        OPENCODE_DB = os.path.expanduser(os.environ.get("OPENCODE_DB") or str(values["opencode_db"]))
        GROK_SESSIONS = os.path.expanduser(os.environ.get("GROK_SESSIONS") or str(values["grok_sessions"]))
        golden_path = Path(args.golden) if args.golden else skill_root / "golden-questions.json"
        state_path = Path(args.state) if args.state else state_dir / "golden-probes.json"
        if not args.skip_golden and not golden_path.is_file():
            print(
                "hindsight-value-report: golden questions are missing at "
                f"{golden_path}. Run: python3 scripts/setup.py, then create the "
                "initial golden questions (see SKILL.md, First run), or use --skip-golden "
                "for a cost-only snapshot.",
                file=sys.stderr,
            )
            return 2
        since = parse_since(args.since)
        report = collect(since, args.period, probe_entries=load_probe_entries(state_path))
        if not args.skip_golden:
            golden = json.loads(golden_path.read_text(encoding="utf-8"))
            if not isinstance(golden, dict) or not isinstance(golden.get("banks"), dict):
                raise ValueError("golden questions file must hold a JSON object with a banks map")
            has_questions = any(
                isinstance(entry, dict) and entry.get("questions")
                for entry in golden["banks"].values()
            )
            if not has_questions:
                print(
                    "hindsight-value-report: golden questions file has no questions yet at "
                    f"{golden_path}. Draft the initial golden questions (see SKILL.md, First run), "
                    "or use --skip-golden for a cost-only snapshot.",
                    file=sys.stderr,
                )
                return 2
            names, sessions = agent_names_and_sessions()
            bank_ids = list(golden["banks"].keys())
            calls_before = recall_call_counts(bank_ids)
            golden_result = evaluate_golden(golden)
            calls_after = recall_call_counts(bank_ids)
            report["quality"] = {
                "golden_file": str(golden_path),
                "golden": golden_result,
                "runtime_audit": audit_runtime_recalls(since, names, sessions, golden),
            }
            probe_entry = {
                "time": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "by_bank": {
                    bank_id: max(0, calls_after.get(bank_id, 0) - calls_before.get(bank_id, 0))
                    for bank_id in bank_ids
                },
            }
            record_probe_entry(probe_entry, state_path)
            report["golden_probes_this_run"] = sum(probe_entry["by_bank"].values())
    except Exception as exc:
        print(f"hindsight-value-report: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else render(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
