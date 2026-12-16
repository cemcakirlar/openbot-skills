# Host verify report page

The declared state names one OpenBot report page by its exact title. Its
content comes from one generator over the verify history, never from a hand
written layout. Dashboard cards are not declared or checked by this skill.

| Surface | Exact title | Generated output | Refresh |
| --- | --- | --- | --- |
| report page | `Host verify · son koşu` | self-contained light HTML | explicit `dashboard_page write` |
| skill inventory page | `Skill config'leri` | self-contained light HTML with v1 fingerprint marker | `host-manager-skill-configs-refresh` routine, explicit `dashboard_page write` |

## One generator, one command

Run from the installed skill folder:

```bash
python3 scripts/dashboard.py page     # HTML for dashboard_page write
python3 scripts/dashboard.py all      # title, page and fingerprint as JSON
```

`all` is the single-command view: one JSON object carrying the exact title, the
page HTML and the result fingerprint. The `page` mode prints exactly the string
a page write needs. Both modes read only `history.jsonl` under the skill state
folder and the skill config; none writes to OpenBot's store and none calls a
model.

Two config keys control the output:

- `dashboard_timezone` defaults to `Europe/Istanbul`. Page times and run labels
  are rendered in that IANA timezone with fixed month abbreviations, so output
  does not depend on the machine locale.
- `dashboard_runs` defaults to `12` and accepts 1 to 60. It sets how many recent
  runs appear in the page table.

Set them with `python3 scripts/setup.py --set dashboard_timezone=Europe/Warsaw`
or `--set dashboard_runs=12`.

## Page template

The report page is a self-contained light HTML document. It uses fixed inline
CSS with `color-scheme: light`, keeps outer padding on desktop and mobile, and
loads no script or network resource. Its pieces, in order, are:

1. A three-stat grid: `Açık fark`, `Temiz kontrol` and `Beklenmeyen`.
   Each stat carries `data-stat`, `data-value` and a `good` or `bad` tone class.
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
`write` with the `html` field.

## When OpenBot adds page refresh

The adapter point is narrow. Keep `page` in `scripts/dashboard.py` a pure
function of history and config. When `dashboard_page` accepts a script refresh
plan, attach `dashboard.py page` output to the page once, then read that new
page field in `scripts/probe.py` (`dashboard_content`) instead of comparing the
marker only, and let `scripts/dashboard_gate.py` and the routine retire or skip
the write when the page reports a refresh command. The marker stays useful as
the template version and result id.

## Verify check

The declared check `dashboard.content` reports one line under DRIFT when the
page is missing, leaves the v2 HTML template, or its marker fingerprint is
behind the last verify result. A repeated clean verify with only new
`recorded_at` or volatile `detail` text keeps the same fingerprint and stays
current. The check only reads OpenBot's store and never rewrites the page.

## Skill config'leri page on a new host

A new or rebuilt host must also install the `Skill config'leri` dashboard page
and its `host-manager-skill-configs-refresh` routine. This page is owned by the
agent that maintains the skill inventory, not by the host-manager page
generator, so its five workspace files must be present in that agent's
workspace on the new host before the page is created:

- `scripts/skill-configs-page.py` renders the page HTML, `--fingerprint` prints
  the current fingerprint and `--all` prints title, icon, HTML and fingerprint
  as JSON.
- `scripts/skill_configs_gate.py` and its launcher `scripts/skill-configs-gate.sh`
  decide whether the stored page is current.
- `scripts/skill-configs-dashboard.md` and `scripts/skill-configs-refresh.md`
  hold the page definition and routine procedure.

Create the page once with one `openbot.dashboard_page` write:

1. List pages and look for the page whose title is exactly `Skill config'leri`.
2. When it exists, write its `pageId` with the generated `html` only and leave
   the other fields alone. When it is absent, write `title: "Skill config'leri"`,
   `icon: "workflow"`, the generated `html` and `sources: ["openbot-skills repo",
   "installed skills", "Shared/openbot-config", "Shared/ela-comfy/config.json"]`.
3. Write the `html` from `python3 scripts/skill-configs-page.py` byte for byte.
   The last line before `</body>` is
   `<!-- skill-configs-dashboard v1 fingerprint=<16 hex fingerprint> -->`; the
   fingerprint hashes the whole page with only the `Son tarama` scan clock
   normalized, so unchanged content keeps the same fingerprint.
4. Link the page to the `host-manager-skill-configs-refresh` routine with
   `routineId` when writing the page. The routine runs in a thread, keeps
   `limitPolicy` wait and `missedPolicy` skip, is scheduled daily at `08:40`
   Europe/Istanbul, and uses check script `skill-configs-gate.sh`.
5. Never call the page `publish` action from here.

The routine gate runs `scripts/skill_configs_gate.py` before each scheduled run.
It compares the current generator fingerprint with the marker in the stored
page HTML and prints `{"wakeAgent": false}` while they match, so an unchanged
host spends no model turn. It wakes the routine when the page is missing, lacks
the v1 marker, carries an older fingerprint, or the generator or page store
fails. On a wake, the routine regenerates the page, writes it with
`openbot.dashboard_page`, calls `openbot.routine_no_update` and sends no
message; on failure it reports one short Turkish sentence naming the error.
Only the page write is allowed in a routine run.

A new host is not done until the page exists with the v1 marker, is linked to
the active `host-manager-skill-configs-refresh` routine, and
`scripts/skill_configs_gate.py --status` reports `verdict: current`.
