---
name: host-manager-dashboard-refresh
check: host-manager-dashboard-gate.sh
gate: dashboard_gate.py
run_in: thread
limit_policy: wait
missed_policy: skip
schedule: {"kind": "daily", "time": "08:30"}
pointer: |
  Dashboard page refresh, run from the host-manager skill.

  Read {{spec_path}} and follow it exactly: how to produce the page markdown,
  which page to write, and the quiet case.

  Never touch the cards or call the page publish action. After updating the page,
  call openbot.routine_no_update and send no message.
---

# Procedure: refresh the Host verify page

The gate runs before this turn and wakes you only when the stored page is stale
or outside the v1 template, so the page needs one rewrite now.

## Where the values come from

`{{skill_dir}}` is the folder this file came from. The generator reads the
skill's own config and verify history; never invent a count, a time or a path
from another machine.

## Run

1. From `{{skill_dir}}` run:

   ```bash
   python3 scripts/dashboard.py page
   ```

   Keep its stdout byte for byte as the page markdown. Do not edit the
   markdown, the stats block or the trailing fingerprint marker.

2. Call `openbot.dashboard_page` with `action: "list"` and look for the page
   whose title is exactly `Host verify · son koşu`.
   - If it exists, call `action: "write"` with its `pageId` and the generated
     `markdown` only. Leave title, icon, sources and routine linking unchanged.
   - If it is absent, call `action: "write"` with `title: "Host verify · son
     koşu"`, `icon: "shield"` and the generated `markdown`.

3. Do not touch the two cards (`Host verify · drift` and `Host verify · koşular`);
   their script refresh runs without a model turn. Never call `publish`.

4. On success call `openbot.routine_no_update` and send no message: the dashboard
   change is the result. If listing or writing fails, send one short Turkish
   sentence naming the error and stop.

Only the page write is allowed; edit no file and no config.
