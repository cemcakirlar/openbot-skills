#!/usr/bin/env python3
"""Decide whether the Skill config'leri dashboard page needs a fresh write.

OpenBot runs this before each scheduled run of the skill-configs refresh
routine and skips the turn when the last printed line is {"wakeAgent": false}.
The gate renders nothing into OpenBot's store: it compares the current page
fingerprint with the marker in the stored page HTML and keeps the latest
checked result in state/skill-configs-dashboard-gate.json.

    python3 scripts/skill_configs_gate.py            # wake only when stale
    python3 scripts/skill_configs_gate.py --force    # wake now and store state
    python3 scripts/skill_configs_gate.py --status   # print verdict, write nothing

Exit codes: 0 reached a decision, even when the decision is to stay asleep.
With --status, a generator or page-store error returns 1.
"""

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
SKILL_DIR = HERE.parent
GENERATOR = HERE / "skill_configs_page.py"
TITLE = "Skill config'leri"
MARKER = re.compile(
    r"<!-- skill-configs-dashboard v1 fingerprint=([0-9a-f]{16}) -->"
)

sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import config  # noqa: E402
import journal  # noqa: E402


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def openbot_dir():
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        return pathlib.Path(override).expanduser()
    return pathlib.Path("~/.config/OpenBot").expanduser()


def page_store_path():
    override = os.environ.get("SKILL_CONFIGS_PAGE_STORE")
    if override:
        return pathlib.Path(override)
    return openbot_dir() / "openbot-dashboard-pages-v1.json"


def state_path():
    override = os.environ.get("SKILL_CONFIGS_GATE_STATE")
    if override:
        return pathlib.Path(override)
    return journal.state_dir() / "skill-configs-dashboard-gate.json"


def agent_name():
    for parent in (SKILL_DIR, *SKILL_DIR.parents):
        if (parent / ".agents").is_dir() or (parent / ".claude").is_dir():
            return parent.name
    return ""


def wake(reason):
    if reason:
        print(f"skill-configs gate: {reason}")
    print('{"wakeAgent": true}')
    return 0


def store_state(state):
    path = state_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    except OSError:
        pass


def generate():
    try:
        done = subprocess.run(
            [sys.executable, str(GENERATOR), "--all"],
            cwd=str(SKILL_DIR),
            capture_output=True,
            text=True,
            timeout=300,
        )
    except Exception as exc:
        return None, f"cannot run generator: {exc}"
    if done.returncode != 0:
        detail = (done.stderr or done.stdout or "").strip().splitlines()
        line = detail[-1] if detail else f"exit {done.returncode}"
        return None, f"generator failed: {line}"
    try:
        payload = json.loads(done.stdout)
    except ValueError as exc:
        return None, f"generator returned invalid JSON: {exc}"
    if not isinstance(payload, dict) or not payload.get("fingerprint"):
        return None, "generator returned no fingerprint"
    return payload, None


def load_page(store):
    try:
        data = json.loads(store.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, f"no dashboard page store at {store}"
    except (OSError, ValueError) as exc:
        return None, f"cannot read dashboard page store: {exc}"
    pages = data.get("pages", data) if isinstance(data, dict) else data
    if isinstance(pages, dict):
        pages = list(pages.values())
    if not isinstance(pages, list):
        return None, "dashboard page store has no pages list"
    matches = [
        page for page in pages
        if isinstance(page, dict) and page.get("title") == TITLE
    ]
    # Prefer this agent's page if a same-titled page exists elsewhere.
    own = [p for p in matches if p.get("agentId") in (None, agent_name())]
    pool = own or matches
    if not pool:
        return None, f"page titled {TITLE!r} is missing"
    return pool[0], None


def marker_fingerprint(page_html):
    match = MARKER.search(str(page_html or ""))
    return match.group(1) if match else ""


def main(argv):
    parser = argparse.ArgumentParser(prog="skill_configs_gate.py")
    parser.add_argument("--force", action="store_true",
                        help="wake now and store the state")
    parser.add_argument("--status", action="store_true",
                        help="print the verdict in words, write nothing")
    args = parser.parse_args(argv)

    try:
        payload, error = generate()
    except config.ConfigMissing as exc:
        if args.status:
            print(f"error: no skill config root: {exc}")
            return 1
        return wake(f"no skill config root: {exc}")
    if error:
        if args.status:
            print(f"error: {error}")
            return 1
        return wake(error)
    current = payload["fingerprint"]
    try:
        store = page_store_path()
        state_path()
    except config.ConfigMissing as exc:
        if args.status:
            print(f"error: no skill config root: {exc}")
            return 1
        return wake(f"no skill config root: {exc}")
    page, error = load_page(store)

    if page is None:
        if args.status:
            print(f"fingerprint: {current}")
            print(f"verdict:     {error}")
            return 0
        store_state({"fingerprint": current, "page_fingerprint": "",
                     "page_updated_at": "", "checked_at": now()})
        return wake(error)

    html_text = str(page.get("html") or "")
    stored = marker_fingerprint(html_text)
    problems = []
    if not stored:
        problems.append("stored page has no skill-configs-dashboard marker")
    elif stored != current:
        problems.append(
            f"stored page fingerprint {stored} differs from current {current}"
        )
    state = {
        "fingerprint": current,
        "page_fingerprint": stored,
        "page_updated_at": str(page.get("updatedAt") or ""),
        "checked_at": now(),
    }

    if args.status:
        print(f"fingerprint: {current}")
        print(f"page:         {stored or 'none'}")
        print(f"updated:      {state['page_updated_at'] or 'unknown'}")
        print("verdict:      " + ("current" if not problems else "; ".join(problems)))
        return 0

    if args.force:
        store_state(state)
        return wake("forced")

    store_state(state)
    if problems:
        return wake("; ".join(problems))
    print(f"skill-configs gate: page {current} current, updated "
          f"{state['page_updated_at'] or 'unknown'}")
    print('{"wakeAgent": false}')
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
