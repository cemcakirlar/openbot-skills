#!/usr/bin/env python3
"""Configure this skill on this host.

Setup probes before it asks. It checks the Hindsight server at the URL from
--url, HINDSIGHT_BASE_URL or the existing config, falling back to the local
service default http://hindsight:8888. A reachable server answers /health and
GET /v1/default/banks; setup then records the base URL, notes which local
session sources exist, adds any bank missing from the golden question file and
writes the ownership manifest. Questions and stale claims already in the golden
file are never overwritten.

    python3 scripts/setup.py
    python3 scripts/setup.py --url http://hindsight.example:8888
    python3 scripts/setup.py --shared-root <Shared path>
    python3 scripts/setup.py --json

The config, golden questions, state and manifest live under
<Shared>/openbot-config/skills/hindsight-value-check/. Exit 0 configured,
2 an answer is needed, 1 error or bad usage.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import config  # noqa: E402

DEFAULT_URL = "http://hindsight:8888"
EMPTY_GOLDEN_DESCRIPTION = (
    "Fixed golden question set for measuring Hindsight recall quality. "
    "Retrieval questions expect a current answer already stored in the bank; "
    "freshness questions expect a current live fact and detect superseded "
    "claims in the top results. Stale-claim patterns are verified against "
    "live sources and carry the UTC time from which the claim became superseded."
)


class Parser(argparse.ArgumentParser):
    """Bad usage is a general error (exit 1); exit 2 means an answer is needed."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def emit(args, result, line):
    print(json.dumps(result, ensure_ascii=False) if args.json else line)


def normalise_url(value):
    """Return a clean http(s) base URL, or empty when the value is not one."""
    url = (value or "").strip().rstrip("/")
    if not url:
        return ""
    try:
        from urllib.parse import urlsplit
        parsed = urlsplit(url)
    except ValueError:
        return ""
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    if parsed.query or parsed.fragment or parsed.username or parsed.password:
        return ""
    return url


def get_json(url, path, timeout):
    request = urllib.request.Request(
        url + path,
        headers={"Accept": "application/json", "User-Agent": "hindsight-value-check/0.1"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        return json.loads(resp.read(4 * 1024 * 1024).decode("utf-8", errors="replace"))


def probe(url):
    """Return (banks, error). The server must answer /health and list its banks."""
    try:
        get_json(url, "/health", 3)
    except Exception as exc:
        return None, f"health check failed: {exc}"
    try:
        data = get_json(url, "/v1/default/banks", 8)
    except Exception as exc:
        return None, f"bank list failed: {exc}"
    entries = data.get("banks") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return None, "bank list response has no banks array"
    banks = sorted(
        str(item.get("bank_id")) for item in entries
        if isinstance(item, dict) and item.get("bank_id")
    )
    return banks, ""


def ensure_golden(path, banks):
    """Add missing banks to the golden file. Return (created, added, questions)."""
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"golden questions file is not valid JSON: {exc}")
        if not isinstance(data, dict) or not isinstance(data.get("banks"), dict):
            raise ValueError("golden questions file must hold a JSON object with a banks map")
        added = []
        for bank in banks:
            if bank not in data["banks"]:
                data["banks"][bank] = {"questions": [], "stale_claims": []}
                added.append(bank)
        if added:
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        questions = sum(
            len(entry.get("questions") or [])
            for entry in data["banks"].values() if isinstance(entry, dict)
        )
        return False, added, questions
    data = {
        "schema": 1,
        "description": EMPTY_GOLDEN_DESCRIPTION,
        "recall": {"budget": "low", "max_tokens": 800, "top_k": 5},
        "banks": {
            bank: {"questions": [], "stale_claims": []}
            for bank in banks
        },
    }
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True, list(banks), 0


def source_status(values):
    return {
        "openbot_db": pathlib.Path(config.openbot_db_path(values)).is_file(),
        "opencode_db": pathlib.Path(os.path.expanduser(values["opencode_db"])).is_file(),
        "grok_sessions": pathlib.Path(os.path.expanduser(values["grok_sessions"])).is_dir(),
    }


def find_openbot_dir(values):
    """The OpenBot data folder that actually holds openbot.db."""
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        return pathlib.Path(override).expanduser()
    seen = []
    record = config.record_openbot_config(values)
    if record:
        seen.append(record)
    current = str(values.get("openbot_db") or "")
    if current and pathlib.Path(current).name == "openbot.db":
        seen.append(str(pathlib.Path(os.path.expanduser(current)).parent))
    seen.append(str(config.default_openbot_dir()))
    seen.append(str(pathlib.Path.home() / ".openbot"))
    for candidate in seen:
        folder = pathlib.Path(candidate)
        if (folder / "openbot.db").is_file():
            return folder
    return None


def discover_host_record(openbot_dir):
    """Unique host record whose openbot_config matches this OpenBot folder."""
    if openbot_dir is None:
        return ""
    try:
        home = config.config_home()
    except config.ConfigMissing:
        return ""
    if home.name == config.CONFIG_HOME_NAME:
        shared = home.parent
    else:
        env_shared = os.environ.get("OPENBOT_SHARED_DIR")
        env_home = os.environ.get("OPENBOT_HOME")
        if env_shared:
            shared = pathlib.Path(env_shared).expanduser()
        elif env_home:
            shared = pathlib.Path(env_home).expanduser() / "Shared"
        else:
            shared = home
    hosts = shared / "openbot-hosts" / "hosts"
    if not hosts.is_dir():
        return ""
    wanted = str(openbot_dir.expanduser().resolve())
    matches = []
    for path in sorted(hosts.glob("*/host.json")):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(document, dict):
            continue
        paths = document.get("paths")
        if not isinstance(paths, dict):
            continue
        value = paths.get("openbot_config")
        if not isinstance(value, str) or not value.strip():
            continue
        if str(pathlib.Path(os.path.expanduser(value.strip())).resolve()) == wanted:
            matches.append(path)
    return str(matches[0]) if len(matches) == 1 else ""


def main(argv):
    parser = Parser(description="Configure Hindsight value check for this host.")
    parser.add_argument("--shared-root",
                        help="the host's Shared folder, holding openbot-config")
    parser.add_argument("--url", help="Hindsight base URL reachable from this host")
    parser.add_argument("--host-record", help="path to this host's host.json record")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.shared_root:
        shared = pathlib.Path(args.shared_root).expanduser()
        os.environ["OPENBOT_SKILLS_HOME"] = str(shared / "openbot-config")

    try:
        config.config_path()
    except config.ConfigMissing as exc:
        ask = (f"ASK: where is this host's Shared folder? ({exc}). "
               "Run: python3 scripts/setup.py --shared-root <Shared path>")
        emit(args, {"status": "shared_root_needed", "ask": ask[5:]}, ask)
        return 2

    try:
        existing = config.read_raw()
    except config.ConfigMissing as exc:
        print(f"config exists but is unusable: {exc}", file=sys.stderr)
        return 1
    values = config.merge(existing)
    if args.host_record:
        record_path = pathlib.Path(os.path.expanduser(args.host_record))
        if not record_path.is_file():
            print(f"error: host record not found at {record_path}", file=sys.stderr)
            return 1
        values["host_record"] = str(record_path)
    elif not values.get("host_record"):
        discovered = discover_host_record(find_openbot_dir(values))
        if discovered:
            values["host_record"] = discovered

    explicit = args.url or os.environ.get("HINDSIGHT_BASE_URL") or os.environ.get("HINDSIGHT_URL")
    candidate = explicit or str(values.get("hindsight_url") or DEFAULT_URL)
    url = normalise_url(candidate)
    if not url:
        print(f"not an http(s) base URL: {candidate}", file=sys.stderr)
        return 1

    banks, error = probe(url)
    if banks is None:
        ask = (f"ASK: what is the Hindsight base URL reachable from this host? "
               f"({error}). Run: python3 scripts/setup.py --url http://<hindsight-host>:8888")
        emit(args, {"status": "url_needed", "probe_error": error, "ask": ask[5:]}, ask)
        return 2

    values["hindsight_url"] = url
    written = config.save(values)
    config.write_manifest()
    golden_file = config.golden_path()
    try:
        created, added, questions = ensure_golden(golden_file, banks)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    sources = source_status(values)
    result = {
        "status": "configured",
        "config": str(written),
        "hindsight_url": url,
        "host_record": values.get("host_record") or "",
        "banks": banks,
        "golden_questions": str(golden_file),
        "golden_created": created,
        "golden_banks_added": added,
        "golden_question_count": questions,
        "local_sources": sources,
    }
    source_text = ", ".join(f"{key}={'found' if ok else 'missing'}" for key, ok in sources.items())
    if questions == 0:
        next_step = ("next: draft the initial golden questions in the file above "
                     "(see SKILL.md, First run); the full audit reports no score until then.")
    else:
        next_step = "next: run the report (see SKILL.md, Run)."
    line = (
        f"configured {written}\n"
        f"hindsight: {url} ({len(banks)} banks: {', '.join(banks) or '-'})\n"
        f"golden: {golden_file} ({questions} questions"
        + (f", created with {len(banks)} bank entries" if created else
           (f", banks added: {', '.join(added)}" if added else ""))
        + ")\n"
        f"local sources: {source_text}\n"
        f"{next_step}"
    )
    emit(args, {**result, "next": next_step}, line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
