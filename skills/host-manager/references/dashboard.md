# Host verify dashboard surfaces

The declared state names three OpenBot surfaces by their exact titles. Their
content comes from one generator over the verify history, never from a hand
written layout:

| Surface | Exact title | Generated output | Refresh |
| --- | --- | --- | --- |
| drift card | `Host verify · drift` | number + caption + trend | `openbot.dashboard` refresh |
| runs card | `Host verify · koşular` | chart block lines | `openbot.dashboard` refresh |
| report page | `Host verify · son koşu` | self-contained light HTML | explicit `dashboard_page write` |

## One generator, one command

Run from the installed skill folder:

```bash
python3 scripts/dashboard.py drift    # output for the drift card refresh command
python3 scripts/dashboard.py runs     # output for the runs card refresh command
python3 scripts/dashboard.py page     # HTML for dashboard_page write
python3 scripts/dashboard.py all      # titles, drift, runs, page and fingerprint as JSON
```

`all` is the single-command install view: one JSON object carrying the exact
titles, the drift card payload, the runs chart block, the page HTML and the
result fingerprint. The three individual modes print exactly the strings a card
refresh or a page write needs. Every mode reads only `history.jsonl` under the
skill state folder and the skill config; none writes to OpenBot's store and none
calls a model.

Two config keys control the output:

- `dashboard_timezone` defaults to `Europe/Istanbul`. Card captions, chart
  labels and page times are rendered in that IANA timezone with fixed month
  abbreviations, so output does not depend on the machine locale.
- `dashboard_runs` defaults to `12` and accepts 1 to 60. It sets how many recent
  runs appear in the runs chart, the drift trend and the page table.

Set them with `python3 scripts/setup.py --set dashboard_timezone=Europe/Warsaw`
or `--set dashboard_runs=12`.

## Card template

The drift card is a `stat` body whose value is the last record's
`counts.drift`. Its caption is

```text
Son doğrulama 14 Ara 2026 22:08 (Europe/Istanbul) · 17 temiz · 0 beklenmeyen
```

If a very long timezone name pushes that over OpenBot's 120 character caption
limit, the generator drops the parenthesised timezone and keeps the local time.
The trend is the last `dashboard_runs` drift counts.

The runs card is a bar chart with one row per run in the same window: header
`run,drift`, label in local `dd.mm hh:mm:ss` form, one non-negative drift count
per run. With no history it emits one placeholder row `kayıt yok,0`, so the
chart block stays valid.

Create or update each card once with `openbot.dashboard` using its exact title
and attach the model-free refresh plan:

```json
{
  "refresh": {
    "command": "python3 .agents/skills/host-manager/scripts/dashboard.py drift",
    "everySeconds": 600
  }
}
```

The command runs in the workspace of the agent that owns the card, so use the
path of that agent's installed copy (`.agents/skills/...` or `.claude/skills/...`)
and the matching mode (`drift` or `runs`). OpenBot allows `everySeconds` from
10 to 86400, stops a command after 20 seconds and reads at most 64 KB of output;
it updates the card without a model turn. A body identical to the stored body
does not bump the card's `updatedAt`, so that field is not a heartbeat. Keep one
agent as the card owner; another agent cannot edit someone else's cards.

## Page template

The report page is a self-contained light HTML document. It uses fixed inline
CSS with `color-scheme: light`, keeps outer padding on desktop and mobile, and
loads no script or network resource. Its pieces, in order, are:

1. A three-card stats grid: `Açık fark`, `Temiz kontrol` and `Beklenmeyen`.
   Each card carries `data-stat`, `data-value` and a `good` or `bad` tone class.
2. A short `Host verify:` intro note and a summary card with badges for the last
   verify time, timezone, host, exit code, declared version and accepted version.
3. `<h2>Açık fark</h2>`: a table with `Kontrol`, `Durum`, `Kapanış sahibi` and
   `Yapılacak`, or `Açık fark yok.`
4. `<h2>Temiz kontroller</h2>`: the count and ids of clean declared checks as
   code pills.
5. `<h2>Son koşular</h2>`: the last `dashboard_runs` records, newest first, with
   local time, exit, clean, drift and unexpected counts.

The last line before `</body>` is the template marker:

```html
<!-- host-manager-dashboard v2 result=<16 hex result fingerprint> -->
```

The generator produces the HTML; publishing is one `openbot.dashboard_page`
write on request, with the exact title `Host verify · son koşu`. With an
existing page, list first and pass its `pageId` with the new `html`; other
fields stay as they are. Create with the exact title and icon when the page is
absent. Never call the page `publish` action from here: that shares a public
link and is a separate owner decision.

## Routine gate for the page

OpenBot pages have no script refresh field. The page is refreshed by a routine
whose gate keeps the model turn asleep while the stored page is current:

```bash
python3 scripts/dashboard_gate.py            # wake only when the page is stale
python3 scripts/dashboard_gate.py --status   # print the verdict, write nothing
python3 scripts/dashboard_gate.py --force    # wake now and store the state
```

`dashboard_gate.py` compares the fingerprint of the last verify result with the
marker in the stored page. The fingerprint covers the result, counts, versions,
host and unexpected lines, plus each declared and drift row's `id`, `status`,
`lane` and `fix`. It deliberately leaves out `recorded_at` and per-check
`detail` text: probes such as `openbot.chat_store` and `history.verify` put a
running message or record count in `detail`, so a repeated clean verify would
otherwise change the fingerprint on every run, stale the page and wake the
routine for nothing. A changed verdict, count or row field still changes the
fingerprint and wakes the routine. The gate stores the last checked fingerprint
in `dashboard-gate.json` in the skill state folder. A missing config or an
unreadable page wakes the agent so the gap is reported; the gate itself always
prints its `wakeAgent` decision and exits 0.

The shipped routine `references/routines/dashboard-refresh.md` runs this gate,
generates the page with `dashboard.py page` and calls `openbot.dashboard_page`
`write` with the `html` field. Cards do not depend on this routine.

## When OpenBot adds page refresh

The adapter point is narrow. Keep `page` in `scripts/dashboard.py` a pure
function of history and config. When `dashboard_page` accepts a script refresh
plan, attach `dashboard.py page` output to the page once, then read that new
page field in `scripts/probe.py` (`dashboard_content`) instead of comparing the
marker only, and let `scripts/dashboard_gate.py` and the routine retire or skip
the write when the page reports a refresh command. The marker stays useful as
the template version and result id.

## Verify check

The declared check `dashboard.content` reports one line under DRIFT when a card
is missing, its refresh command does not point at `dashboard.py <mode>`, its
body does not match the v1 template, its refresh failed, the page is missing or
leaves the v2 HTML template, or its marker fingerprint is behind the last
verify result. A repeated clean verify with only new `recorded_at` or
volatile `detail` text keeps the same fingerprint and stays current. A card
still showing the previous result is tolerated only while the last record is
younger than its refresh interval plus one minute.
The check only reads OpenBot's store and never rewrites cards or pages.
