#!/usr/bin/env python3
"""Render the host verify dashboard surfaces from the verify history.

One source, four outputs: the drift card (a number with a caption), the runs
card (a chart of drift counts), the report page (self-contained light HTML), or
all three in one JSON document. Nothing here calls a model and nothing writes
to OpenBot's store.

    python3 scripts/dashboard.py drift    # openbot.dashboard refresh output
    python3 scripts/dashboard.py runs     # openbot.dashboard refresh output
    python3 scripts/dashboard.py page     # HTML for dashboard_page write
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
from html import escape as html_escape
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402
import journal  # noqa: E402

TEMPLATE_VERSION = "v2"
MARKER = re.compile(r"<!-- host-manager-dashboard v2 result=([0-9a-f]{16}) -->")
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


def marker_fingerprint(page):
    match = MARKER.search(str(page or ""))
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


def esc(value):
    return html_escape(str(value if value is not None else ""), quote=True)


def stats_html(entry):
    """The three stat cards, with stable data attributes for the template check."""
    names = ("drift", "ok", "unexpected")
    cards = []
    for name, line in zip(names, stats_lines(entry)):
        value, label, note, tone = line.split(" | ")
        cards.append(
            f'<div class="stat {tone}" data-stat="{name}" data-value="{value}">'
            f'<div class="num">{value}</div>'
            f'<div class="lbl">{esc(label)}</div>'
            f'<div class="note">{esc(note)}</div></div>'
        )
    return '<div class="stats">' + "".join(cards) + "</div>"


PAGE_CSS = """
* { box-sizing: border-box; }
html { background: #f6f4ef; color-scheme: light; }
html, body { margin: 0; }
body { --background: #f6f4ef; --foreground: #24211c; --muted-foreground: #6a655b; --muted: #eceae3; --card: #ffffff; --card-foreground: #24211c; --border: #d9d4c8; --accent: #9a5b13; --destructive: #b42318; --success: #2f7d32; --radius: 12px; background: #f6f4ef; color: var(--foreground); font-family: var(--font-sans, system-ui, -apple-system, "Segoe UI", sans-serif); font-size: 14px; line-height: 1.5; }
p { margin: 0; }
code { font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); font-size: 0.9em; background: var(--muted); padding: 1px 5px; border-radius: 5px; overflow-wrap: anywhere; }
.wrap { display: flex; flex-direction: column; gap: 16px; padding: 16px 18px 20px; }
.tab-intro { margin: 0; padding: 8px 10px; border: 1px solid var(--border); border-radius: 8px; background: var(--card); color: var(--muted-foreground); font-size: 12.5px; line-height: 1.45; }
.tab-intro strong { color: var(--foreground); }
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; }
.stat { background: var(--card); border: 1px solid var(--border); border-radius: var(--radius, 12px); padding: 12px 14px; color: var(--card-foreground, var(--foreground)); }
.stat .num { font-size: 26px; font-weight: 700; line-height: 1.1; }
.stat .lbl { font-weight: 600; margin-top: 2px; }
.stat .note { color: var(--muted-foreground); font-size: 12px; margin-top: 4px; }
.stat.good .num { color: var(--success); }
.stat.bad .num { color: var(--destructive); }
.card { background: var(--card); border: 1px solid var(--border); border-radius: var(--radius, 12px); padding: 14px; color: var(--card-foreground, var(--foreground)); display: flex; flex-direction: column; gap: 10px; }
.card h2 { font-size: 16px; margin: 0; }
.card h2 .count { color: var(--muted-foreground); font-weight: 400; font-size: 12px; }
.badges { display: flex; flex-wrap: wrap; gap: 6px; }
.badge { font-size: 12px; padding: 2px 8px; border: 1px solid var(--border); border-radius: 999px; color: var(--muted-foreground); white-space: nowrap; }
.badge strong { color: var(--foreground); font-weight: 600; }
.badge.good { color: var(--success); border-color: var(--success); }
.badge.bad { color: var(--destructive); border-color: var(--destructive); }
.tablewrap { overflow-x: auto; -webkit-overflow-scrolling: touch; border: 1px solid var(--border); border-radius: 8px; background: var(--card); }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
table.drift { min-width: 600px; table-layout: fixed; }
table.runs { min-width: 480px; }
th { text-align: left; color: var(--muted-foreground); font-weight: 600; padding: 8px 12px; border-bottom: 1px solid var(--border); white-space: nowrap; }
td { padding: 8px 12px; border-bottom: 1px solid var(--border); vertical-align: top; }
tr:last-child td { border-bottom: none; }
td.nowrap { white-space: nowrap; }
td.num { font-variant-numeric: tabular-nums; font-weight: 600; }
td.bad { color: var(--destructive); }
.clean-ok { padding: 8px 10px; border: 1px solid var(--border); border-radius: 8px; background: var(--muted); color: var(--success); font-weight: 600; font-size: 13px; }
.empty { color: var(--muted-foreground); font-style: italic; }
.pills { display: flex; flex-wrap: wrap; gap: 6px; }
.pills code { font-size: 12px; padding: 3px 7px; border: 1px solid var(--border); border-radius: 6px; background: var(--card); }
.hint { color: var(--muted-foreground); font-size: 12px; }
.foot { display: flex; flex-direction: column; gap: 4px; color: var(--muted-foreground); font-size: 12px; border-top: 1px solid var(--border); padding-top: 10px; }
@media (max-width: 560px) {
  .wrap { padding: 12px 12px 16px; }
  th, td { padding: 7px 6px; }
  .stat .num { font-size: 22px; }
}
"""


def page_html(entries, cfg):
    """The self-contained light HTML report page for the latest verify record."""
    name, tz, runs = settings(cfg)
    last = entries[-1] if entries else None
    fingerprint = result_fingerprint(last)
    parts = [stats_html(last)]
    parts.append(
        '<p class="tab-intro"><strong>Host verify:</strong> Bildirilen host durumu ile '
        'bu makinenin gerçek durumunu karşılaştıran son doğrulama koşusunun özeti. '
        'Açık farklar, temiz kontroller ve son koşular aşağıda listelenir.</p>'
    )
    if last:
        host = str(last.get("host") or "bilinmeyen host")
        badges = [
            f'<span class="badge">son doğrulama <strong>{esc(stamp(last, tz))}</strong></span>',
            f'<span class="badge">{esc(name)}</span>',
            f'<span class="badge">host <code>{esc(host)}</code></span>',
            f'<span class="badge">çıkış kodu <strong>{esc(last.get("exit"))}</strong></span>',
            f'<span class="badge">bildirilen durum v<strong>{esc(last.get("declared_version"))}</strong></span>',
            f'<span class="badge">bu host v<strong>{esc(last.get("accepted_version"))}</strong> kabul etmiş</span>',
        ]
        parts.append('<div class="card"><div class="badges">' + "".join(badges) + "</div></div>")
    else:
        parts.append(
            '<div class="card"><p class="empty">Henüz doğrulama kaydı yok. '
            '<code>hm verify</code> çalıştırıldığında bu sayfa dolar.</p></div>'
        )

    drift = (last.get("drift") or []) if last else []
    if not drift:
        drift_body = '<p class="clean-ok">Açık fark yok.</p>'
    else:
        rows = []
        for row in drift:
            status = str(row.get("status") or "")
            lane = str(row.get("lane") or "")
            fix = str(row.get("fix") or "")
            rows.append(
                "<tr>"
                f'<td><code>{esc(row.get("id"))}</code></td>'
                f'<td><span class="badge bad">{esc(status)}</span></td>'
                f'<td>{esc(lane) if lane else "<span class=\"empty\">yok</span>"}</td>'
                f'<td>{esc(fix) if fix else "<span class=\"empty\">yok</span>"}</td>'
                "</tr>"
            )
        drift_body = (
            '<div class="tablewrap"><table class="drift">'
            '<colgroup><col style="width:30%"><col style="width:13%">'
            '<col style="width:15%"><col style="width:42%"></colgroup>'
            "<thead><tr><th>Kontrol</th><th>Durum</th>"
            "<th>Kapanış sahibi</th><th>Yapılacak</th></tr></thead>"
            f'<tbody>{"".join(rows)}</tbody></table></div>'
        )
    parts.append(f'<div class="card"><h2>Açık fark</h2>{drift_body}</div>')

    clean = (last.get("declared") or []) if last else []
    if clean:
        pills = "".join(f'<code>{esc(row.get("id"))}</code>' for row in clean)
        clean_body = (
            f'<p class="hint">{len(clean)} kontrol bildirilen durumla uyumlu.</p>'
            f'<div class="pills">{pills}</div>'
        )
    else:
        clean_body = '<p class="empty">Temiz kontrol yok.</p>'
    parts.append(
        f'<div class="card"><h2>Temiz kontroller <span class="count">{len(clean)}</span></h2>'
        f"{clean_body}</div>"
    )

    if entries:
        run_rows = []
        for entry in entries[-runs:][::-1]:
            item = counts(entry)
            exit_value = entry.get("exit")
            exit_class = "good" if exit_value == 0 else "bad"
            drift_class = "bad" if item["drift"] else ""
            unexpected_class = "bad" if item["unexpected"] else ""
            run_rows.append(
                "<tr>"
                f'<td class="nowrap">{esc(stamp(entry, tz))}</td>'
                f'<td class="nowrap"><span class="badge {exit_class}">{esc(exit_value)}</span></td>'
                f'<td class="num">{item["ok"]}</td>'
                f'<td class="num {drift_class}">{item["drift"]}</td>'
                f'<td class="num {unexpected_class}">{item["unexpected"]}</td>'
                "</tr>"
            )
        runs_body = (
            '<div class="tablewrap"><table class="runs"><thead><tr>'
            "<th>Zaman</th><th>Çıkış</th><th>Temiz</th><th>Fark</th><th>Beklenmeyen</th>"
            f'</tr></thead><tbody>{"".join(run_rows)}</tbody></table></div>'
        )
    else:
        runs_body = '<p class="empty">Henüz koşu yok.</p>'
    parts.append(
        f'<div class="card"><h2>Son koşular <span class="count">son {runs} / toplam {len(entries)}</span></h2>'
        f"{runs_body}</div>"
    )
    parts.append(
        '<footer class="foot">'
        f'<span>Kaynak: <code>history.jsonl</code> ({len(entries)} kayıt). Kartlar kendi '
        "kendine tazelenir; bu sayfa sonuç değiştiğinde yenilenir.</span>"
        "<span>Bu sayfa hm verify geçmişinden üretilen anlık bir görüntüdür; "
        "sonuç değişmediği sürece yeniden yazılmaz.</span>"
        "</footer>"
    )
    return (
        "<!doctype html>\n<html lang=\"tr\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        "<title>Host verify · son koşu</title>\n"
        f"<style>{PAGE_CSS}</style>\n</head>\n<body>\n<div class=\"wrap\">\n"
        + "\n".join(parts)
        + "\n</div>\n"
        + marker_line(fingerprint)
        + "\n</body>\n</html>\n"
    )


def validate_page(content, entry, cfg):
    """Problems that keep a page outside the v2 HTML template or behind its result."""
    problems = []
    settings(cfg)
    text = str(content or "")
    match = MARKER.search(text)
    current = result_fingerprint(entry)
    if not match:
        problems.append("page is outside the v2 HTML template (fingerprint marker missing)")
    elif match.group(1) != current:
        problems.append(
            f"page is stale (result {match.group(1)}, last verify result {current})"
        )
    if stats_html(entry) not in text:
        problems.append("page stats block does not match the v2 HTML template")
    required = ["Host verify:", "<h2>Açık fark</h2>", "Temiz kontroller", "Son koşular"]
    drift = (entry.get("drift") or []) if entry else []
    clean = (entry.get("declared") or []) if entry else []
    if drift:
        required += ["<th>Kontrol</th>", "<th>Durum</th>",
                     "<th>Kapanış sahibi</th>", "<th>Yapılacak</th>"]
        for row in drift:
            required.append(f"<code>{esc(row.get('id'))}</code>")
    else:
        required.append("Açık fark yok.")
    if entry:
        required += ["<th>Zaman</th>", "<th>Çıkış</th>", "<th>Temiz</th>",
                     "<th>Fark</th>", "<th>Beklenmeyen</th>"]
    else:
        required.append("Henüz koşu yok.")
    for row in clean:
        required.append(f"<code>{esc(row.get('id'))}</code>")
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
        "page": page_html(entries, cfg),
        "fingerprint": result_fingerprint(entries[-1] if entries else None),
    }


def openbot_dir():
    override = os.environ.get("OPENBOT_CONFIG_DIR")
    if override:
        return pathlib.Path(override).expanduser()
    return pathlib.Path("~/.config/OpenBot").expanduser()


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
            print(page_html(entries, cfg))
        else:
            print(json.dumps(render_all(entries, cfg), ensure_ascii=False, indent=2))
    except ValueError as exc:
        print(f"error: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
