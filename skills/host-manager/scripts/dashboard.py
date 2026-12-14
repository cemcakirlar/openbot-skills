#!/usr/bin/env python3
"""Render the host verify dashboard surfaces from the verify history.

One source, four outputs: the drift card (a number with a caption), the runs
card (a chart of drift counts), the report page (markdown), or all three in one
JSON document. Nothing here calls a model and nothing writes to OpenBot's store.

    python3 scripts/dashboard.py drift    # openbot.dashboard refresh output
    python3 scripts/dashboard.py runs     # openbot.dashboard refresh output
    python3 scripts/dashboard.py page     # markdown for dashboard_page write
    python3 scripts/dashboard.py all      # title, drift, runs and page as JSON

Exit codes: 0 rendered, 1 error or bad usage, 2 setup required (run
scripts/setup.py).
"""

import hashlib
import json
import os
import pathlib
import re
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import journal  # noqa: E402

TEMPLATE_VERSION = "v1"
MARKER = re.compile(r"<!-- host-manager-dashboard v1 result=([0-9a-f]{16}) -->")
TITLES = {
    "drift": "Host verify · drift",
    "runs": "Host verify · koşular",
    "page": "Host verify · son koşu",
}
DEFAULT_TIMEZONE = "Europe/Istanbul"
DEFAULT_RUNS = 12
MAX_RUNS = 60
MONTHS = ("Oca", "Şub", "Mar", "Nis", "May", "Haz",
          "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara")
DASHBOARD_FILES = {
    "card": "openbot-dashboard-v1.json",
    "page": "openbot-dashboard-pages-v1.json",
}


def settings(cfg):
    """The display timezone, its ZoneInfo and the recent-run window."""
    name = str(cfg.get("dashboard_timezone") or DEFAULT_TIMEZONE).strip()
    try:
        tz = ZoneInfo(name)
    except Exception as exc:
        raise ValueError(f"unknown dashboard_timezone {name!r}: {exc}") from exc
    raw = cfg.get("dashboard_runs", DEFAULT_RUNS)
    try:
        runs = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"dashboard_runs must be a number from 1 to {MAX_RUNS}") from exc
    if runs < 1 or runs > MAX_RUNS:
        raise ValueError(f"dashboard_runs must be a number from 1 to {MAX_RUNS}")
    return name, tz, runs


def parse_time(raw):
    return datetime.strptime(str(raw), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def local_moment(entry, tz):
    try:
        return parse_time(entry.get("recorded_at", "")).astimezone(tz)
    except ValueError:
        return None


def stamp(entry, tz):
    """Local date and minute, locale independent: 14 Ara 2026 22:08."""
    moment = local_moment(entry, tz)
    if moment is None:
        return str(entry.get("recorded_at", ""))[:16]
    return (f"{moment.day} {MONTHS[moment.month - 1]} {moment.year} "
            f"{moment.hour:02d}:{moment.minute:02d}")


def chart_stamp(entry, tz):
    """A compact local label for the chart axis."""
    moment = local_moment(entry, tz)
    if moment is None:
        return str(entry.get("recorded_at", ""))[:14]
    return (f"{moment.day:02d}.{moment.month:02d} "
            f"{moment.hour:02d}:{moment.minute:02d}:{moment.second:02d}")


def counts(entry):
    raw = entry.get("counts") if isinstance(entry, dict) else {}
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for key in ("ok", "drift", "unexpected"):
        try:
            out[key] = int(raw.get(key) or 0)
        except (TypeError, ValueError):
            out[key] = 0
    return out


def age_seconds(entry):
    try:
        moment = parse_time(entry.get("recorded_at", ""))
    except (AttributeError, ValueError):
        return float("inf")
    return max(0.0, (datetime.now(timezone.utc) - moment).total_seconds())


FINGERPRINT_ROW_FIELDS = ("id", "status", "lane", "fix")


def fingerprint_rows(rows):
    """Keep only the verdict fields of declared and drift rows.

    `detail` is left out on purpose: probes such as `openbot.chat_store` and
    `history.verify` put a running message or record count there, so the text
    changes on every verify even when the verdict stays clean.
    """
    if not isinstance(rows, list):
        return rows
    out = []
    for row in rows:
        if isinstance(row, dict):
            out.append({key: row.get(key) for key in FINGERPRINT_ROW_FIELDS})
        else:
            out.append(row)
    return out


def result_fingerprint(entry):
    """A stable id for one verify result.

    `recorded_at` and per-check `detail` text are left out on purpose: a clean
    run repeated next week has the same result, and rewriting the page with only
    a new clock time or a changed message count would wake the routine model for
    nothing. Any change in exit code, counts, versions, host, unexpected lines,
    or a row's id, status, lane or fix changes the fingerprint.
    """
    if entry is None:
        payload = {"history": "empty"}
    else:
        payload = {
            key: entry.get(key)
            for key in ("host", "status", "exit", "declared_version",
                        "accepted_version", "counts", "unexpected")
        }
        payload["declared"] = fingerprint_rows(entry.get("declared"))
        payload["drift"] = fingerprint_rows(entry.get("drift"))
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def marker_line(fingerprint):
    return f"<!-- host-manager-dashboard {TEMPLATE_VERSION} result={fingerprint} -->"


def marker_fingerprint(markdown):
    match = MARKER.search(str(markdown or ""))
    return match.group(1) if match else None


def drift_card(entries, cfg):
    """The stat card body input: latest drift count, caption and trend."""
    name, tz, runs = settings(cfg)
    if not entries:
        return {"number": "0", "caption": "Henüz doğrulama kaydı yok"}
    last = entries[-1]
    count = counts(last)
    caption = (f"Son doğrulama {stamp(last, tz)} ({name}) · "
               f"{count['ok']} temiz · {count['unexpected']} beklenmeyen")
    if len(caption) > 120:
        caption = (f"Son doğrulama {stamp(last, tz)} · "
                   f"{count['ok']} temiz · {count['unexpected']} beklenmeyen")
    trend = [counts(entry)["drift"] for entry in entries[-runs:]]
    return {"number": str(count["drift"]), "caption": caption, "trend": trend}


def drift_body(entries, cfg):
    """The stored OpenBot card body the drift refresh command produces."""
    card = drift_card(entries, cfg)
    body = {"kind": "stat", "value": card["number"], "caption": card["caption"]}
    if "trend" in card:
        body["trend"] = card["trend"]
    return body


def runs_chart(entries, cfg):
    """Chart block lines for the last N runs: one drift count per run."""
    _, tz, runs = settings(cfg)
    lines = [
        "type: bar",
        f"title: Host verify · son {runs} koşu farkı",
        "run,drift",
    ]
    window = entries[-runs:]
    if not window:
        lines.append("kayıt yok,0")
    else:
        for entry in window:
            lines.append(f"{chart_stamp(entry, tz)},{counts(entry)['drift']}")
    return "\n".join(lines)


def stats_lines(entry):
    count = counts(entry)
    return [
        f"{count['drift']} | Açık fark | son doğrulama | "
        f"{'bad' if count['drift'] else 'good'}",
        f"{count['ok']} | Temiz kontrol | declared + info | good",
        f"{count['unexpected']} | Beklenmeyen | UNEXPECTED satırı | "
        f"{'bad' if count['unexpected'] else 'good'}",
    ]


def cell(value):
    return str(value if value is not None else "").replace("|", "\\|").replace("\n", " ")


def page_markdown(entries, cfg):
    """The report page markdown for the latest verify record."""
    name, tz, runs = settings(cfg)
    last = entries[-1] if entries else None
    count = counts(last)
    fingerprint = result_fingerprint(last)
    out = []
    if last:
        host = str(last.get("host") or "bilinmeyen host")
        out.append(
            f"Son doğrulama **{stamp(last, tz)}** ({name}) tarihinde `{host}` "
            f"üzerinde çalıştı: çıkış kodu `{last.get('exit')}`, "
            f"**{count['drift']} açık fark**, **{count['ok']} temiz kontrol**, "
            f"**{count['unexpected']} beklenmeyen** kayıt."
        )
        out += ["",
                f"Bildirilen durum v{last.get('declared_version')}, bu host "
                f"v{last.get('accepted_version')} kabul etmiş."]
    else:
        out.append("Henüz doğrulama kaydı yok. `hm verify` çalıştırıldığında "
                   "bu sayfa dolar.")
    out += ["", "```stats", *stats_lines(last), "```", "", "## Açık fark", ""]
    drift = (last.get("drift") or []) if last else []
    if drift:
        out += ["| Kontrol | Durum | Kapanış sahibi | Yapılacak |",
                "|---|---|---|---|"]
        for row in drift:
            out.append(
                f"| `{cell(row.get('id'))}` | {cell(row.get('status'))} | "
                f"{cell(row.get('lane', ''))} | {cell(row.get('fix', ''))} |"
            )
    else:
        out.append("Açık fark yok.")
    out += ["", "## Temiz kontroller", ""]
    clean = (last.get("declared") or []) if last else []
    if clean:
        ids = ", ".join(f"`{cell(row.get('id'))}`" for row in clean)
        out.append(f"**{len(clean)} kontrol temiz:** {ids}.")
    else:
        out.append("Temiz kontrol yok.")
    out += ["", "## Son koşular", ""]
    if entries:
        out += ["| Zaman | Çıkış | Temiz | Fark | Beklenmeyen |",
                "|---|---|---|---|---|"]
        for entry in entries[-runs:][::-1]:
            item = counts(entry)
            out.append(
                f"| {stamp(entry, tz)} | {entry.get('exit')} | {item['ok']} | "
                f"{item['drift']} | {item['unexpected']} |"
            )
    else:
        out.append("Henüz koşu yok.")
    out += ["",
            f"Kaynak: `history.jsonl` ({len(entries)} kayıt). Kartlar kendi "
            "kendine tazelenir; bu sayfa sonuç değiştiğinde yenilenir.",
            "", marker_line(fingerprint)]
    return "\n".join(out)


def validate_page(markdown, entry, cfg):
    """Problems that keep a page outside the v1 template or behind its result."""
    problems = []
    settings(cfg)
    text = str(markdown or "")
    match = MARKER.search(text)
    current = result_fingerprint(entry)
    if not match:
        problems.append("page is outside the v1 template (fingerprint marker missing)")
    elif match.group(1) != current:
        problems.append(
            f"page is stale (result {match.group(1)}, last verify result {current})"
        )
    blocks = re.findall(r"```stats\n(.*?)\n```", text, re.S)
    expected_stats = "\n".join(stats_lines(entry))
    if len(blocks) != 1 or blocks[0].strip() != expected_stats:
        problems.append("page stats block does not match the v1 template")
    required = ["## Açık fark", "## Temiz kontroller", "## Son koşular"]
    drift = (entry.get("drift") or []) if entry else []
    clean = (entry.get("declared") or []) if entry else []
    if drift:
        required += ["| Kontrol | Durum | Kapanış sahibi | Yapılacak |"]
        for row in drift:
            required.append(f"`{row.get('id')}`")
    else:
        required.append("Açık fark yok.")
    if entry:
        required += ["| Zaman | Çıkış | Temiz | Fark | Beklenmeyen |"]
    else:
        required.append("Henüz koşu yok.")
    for row in clean:
        required.append(f"`{row.get('id')}`")
    for token in required:
        if token not in text:
            problems.append(f"page is missing template piece: {token}")
            break
    return problems


def render_all(entries, cfg):
    return {
        "titles": dict(TITLES),
        "drift": drift_card(entries, cfg),
        "runs": runs_chart(entries, cfg),
        "page": page_markdown(entries, cfg),
        "fingerprint": result_fingerprint(entries[-1] if entries else None),
    }


def openbot_dir():
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        return pathlib.Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = pathlib.Path(xdg) if xdg else pathlib.Path("~/.config").expanduser()
    return base / "OpenBot"


def read_store(kind):
    path = openbot_dir() / DASHBOARD_FILES[kind]
    if not path.is_file():
        return None, f"no OpenBot dashboard {kind} store at {path}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"cannot read {path}: {exc}"
    return data, ""


def find_page(title):
    data, error = read_store("page")
    if error:
        return None, error
    for row in data.get("pages") or []:
        if isinstance(row, dict) and str(row.get("title", "")) == title:
            return row, ""
    return None, f"no page titled {title!r}"


def main(argv):
    parser = config.Parser(prog="dashboard.py")
    parser.add_argument("mode", nargs="?", default="all",
                        choices=["drift", "runs", "page", "all"])
    args = parser.parse_args(argv)

    cfg = config.require()
    if cfg is None:
        return 2
    entries = journal.read()
    try:
        if args.mode == "drift":
            print(json.dumps(drift_card(entries, cfg), ensure_ascii=False))
        elif args.mode == "runs":
            print(runs_chart(entries, cfg))
        elif args.mode == "page":
            print(page_markdown(entries, cfg))
        else:
            print(json.dumps(render_all(entries, cfg), ensure_ascii=False, indent=2))
    except ValueError as exc:
        print(f"error: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
