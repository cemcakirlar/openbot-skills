---
name: host-manager-skill-configs-refresh
check: host-manager-skill-configs-gate.sh
gate: skill_configs_gate.py
run_in: thread
limit_policy: wait
missed_policy: skip
schedule: {"kind": "daily", "time": "08:40"}
pointer: |
  Dashboard page refresh for the Skill config'leri page, run from the host-manager skill.

  Read {{spec_path}} and follow it exactly: how to produce the page HTML,
  which page to write, and the quiet case.

  Never call the page publish action. After updating the page, call
  openbot.routine_no_update and send no message.
---

# Procedure: refresh the Skill config'leri page

The gate runs before this turn and wakes you only when the stored page is
missing, outside the v1 HTML template, or its fingerprint differs from the
current inventory and config content. One rewrite is enough now.

## Where the values come from

The generator ships in this skill at `scripts/skill_configs_page.py`. Run it
from the installed host-manager skill folder, the folder this routine spec came
from. It reads the OpenBot skills inventory and live config files on this host.
Never invent a count, a time, a path or a skill row yourself.

## Run

1. From the skill folder run:

   ```bash
   python3 scripts/skill_configs_page.py
   ```

   Keep its stdout byte for byte as the page HTML. Do not edit the HTML, the
   stats cards, the tabs or the trailing fingerprint marker.

2. Call `openbot.dashboard_page` with `action: "list"` and look for the page
   whose title is exactly `Skill config'leri`.
   - If it exists, call `action: "write"` with its `pageId` and the generated
     `html` only. Leave title, icon, sources and routine linking unchanged.
   - If it is absent, call `action: "write"` with `title: "Skill config'leri"`,
     `icon: "workflow"`, the generated `html`, and `sources: ["openbot-skills
     repo", "installed skills", "Shared/openbot-config",
     "Shared/ela-comfy/config.json"]`.

3. Never call `publish`.

4. On success call `openbot.routine_no_update` and send no message: the
   dashboard change is the result. If listing or writing fails, send one short
   Turkish sentence naming the error and stop.

Only the page write is allowed; edit no file and no config.
