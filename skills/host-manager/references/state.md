# Declared state and host config

Two places, and no fact lives in both of them.

| Place | Lives | Holds | Written by |
|---|---|---|---|
| `state/declared.json` | inside the skill | the standard: kinds, thresholds, lanes, a version | the skill's revision |
| `<Shared>/openbot-config/skills/host-manager/config.json` | the host | the intent: paths, repos, accounts, parked checks, the accepted version, the standing-directives path and how a workspace file is framed, the chat-store path, the agent email form, and where this host registers itself | `scripts/setup.py` on a first run, `hm apply` for `state_version`, `hm register` for the bootstrap keys |
| `<Shared>/openbot-config/host/directives.md` | the host | the owner's standing rules, one block carried into every workspace | the owner and the installing agent, once per machine; `setup.py --directives empty` writes an empty skeleton, `--directives sample:<name>` copies a sample from `samples/directives/` |
| `<Shared>/openbot-config/skills/host-manager/state/` | the host | verify history and routine gate fingerprints | `hm verify` and the gate scripts |
| OpenBot data folder | the host | OpenBot's own store: `openbot.db`, the dashboard page JSON files and avatars, read-only for this skill. The folder is recorded in `hosts/<host>/host.json` as `paths.openbot_config`; `OPENBOT_CONFIG_DIR` overrides it for one run. | OpenBot itself; `host-manager` setup probes it from `openbot.db` and `hm register` writes it into the record, never by hand |

`<Shared>` is the host's Shared folder, found beside its Agents folder. The
shared config root is `<Shared>/openbot-config`; it resolves from
`OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`, `OPENBOT_HOME`, walking up from the
working directory and the running script for an OpenBot root with `Agents` and
`Shared`, then `~/OpenBot/Shared/openbot-config` when it exists. Deleting that
one root removes every config, state, cache and scratch file this skill owns.
`OPENBOT_SKILLS_CONFIG` overrides the config file path and
`OPENBOT_SKILLS_STATE` overrides the state folder for tests and maintenance.

## Declared state

Ships with the skill, so every host reads the same standard.

```json
{
  "version": 1,
  "tools":   [{"id": "tool.git", "cmd": "git", "min": "2.30", "lane": "owner", "fix": "install git 2.30 or newer"}],
  "paths":   [{"id": "path.agents_root", "from": "agents_root", "lane": "host", "fix": "..."}],
  "disk":    [{"id": "disk.shared_root", "from": "shared_root", "min_free_gb": 5, "lane": "owner", "fix": "..."}],
  "info":    [{"id": "info.agents", "kind": "agents", "lane": "host"}],
  "system_folders": [{"name": "openbot-workflow-builder", "why": "OpenBot creates it for the workflow canvas assistant"}],
  "directives": [{"id": "directives.workspaces", "lane": "owner", "fix": "fix the flagged AGENTS.md by hand, or run hm apply when safe"}],
  "openbot": [{"id": "openbot.chat_store", "kind": "chat_store", "lane": "owner", "fix": "..."}],
  "dashboard": [
    {"id": "dashboard.page.last_run", "kind": "page", "title": "Host verify · son koşu", "lane": "owner", "fix": "..."},
    {"id": "dashboard.content", "kind": "content", "lane": "owner", "fix": "run python3 scripts/dashboard.py page and write the page"}
  ],
  "history": [{"id": "history.verify", "max_age_hours": 192, "lane": "owner", "fix": "run hm verify"}]
}
```

- **`id`** is the name a report prints and the key a park uses. Keep it stable.
- **`lane`** is `host` when `hm apply` can close it, `owner` when a person must.
- **`min`** is optional. Without it the check reports presence only, because some
  CLIs write a little state when they print their version, and `verify` promises
  to write nothing but its own record.
- **`from`** names a config key, never a literal path. A declared file that
  carries one machine's folder is no longer portable.
- **`system_folders`** names a folder that OpenBot creates under the agents root
  itself, with the reason. Anything else that is not an agent workspace stays
  under `UNEXPECTED`, so a real stray folder still shows up.
- **`dashboard`** names the report page by its **exact title**, read from
  the OpenBot dashboard store. `kind` is `page` or `content`. A title that no
  longer exists is drift, so a rename shows up instead of passing quietly.
  `content` is the separate `dashboard.content` line: the report page must
  carry the current result fingerprint and v2 HTML layout described in
  `references/dashboard.md`. The page fingerprint ignores `recorded_at` and
  per-check `detail` text so a repeated clean verify does not stale it.
  Dashboard cards are not declared or checked.
- **`history`** names the last verify run and its `max_age_hours`. Set it a day
  above the routine interval: a weekly check that stops firing should surface
  before the second week.
- **`directives`** compares every agent workspace `AGENTS.md` with the owner's
  directives file. `in-sync` and `no-workspace` are ok; one identical older block
  or a fresh workspace with one clear role section is `host` lane and `hm apply`
  carries the block; a split fleet, a doubled boundary or a missing role section
  is `owner` lane. The check never edits the directives file.
- **`openbot`** with `kind: "chat_store"` checks the local OpenBot chat store from
  `chat_db_path` (or `<OpenBot config folder>/openbot.db` when empty) and proves
  the three expected tables exist: `projection_agents`, `projection_threads`,
  `projection_thread_messages`. The check opens the store read-only.
- **`version`** goes up when a requirement is added, changed or dropped. A host
  that carries an older accepted version is behind, and one `hm apply` closes it.

## Host config

```json
{
  "paths": {"agents_root": "~/OpenBot/Agents", "shared_root": "~/OpenBot/Shared", "openbot_config": ""},
  "repos": [
    {"id": "repo.example", "path": "{shared_root}/example", "remote": "https://example.com/example.git"},
    {"id": "repo.agent-example", "path": "{agents_root}/{me_folder}/developer/example", "remote": "https://example.com/example.git", "scope": "agent"}
  ],
  "accounts": [{"id": "account.example", "match": "example", "lane": "owner"}],
  "checks_disabled": [{"id": "tool.gh", "reason": "this host never talks to GitHub"}],
  "state_version": 1,
  "directives_path": "",
  "header_note": "Read this file alongside `_my_agent_notes.md`.",
  "role_heading": "# Role Specifics",
  "agent_prefix": "agent-",
  "agent_email_pattern": "{agent}@{host}.example.com",
  "chat_db_path": "",
  "dashboard_timezone": "Europe/Istanbul",
  "dashboard_runs": 12,
  "runtime": "docker"
}
```

- **`paths`** may use `~`. `{shared_root}` and the other path keys are available
  inside `repos[].path`, and so is `{me_folder}`.
- **`{me_folder}`** is the name of the agent workspace the running copy of this
  skill sits in. It is filled only when that copy lives under `agents_root`;
  otherwise the line is `unverified` with the reason, because a config read by
  every agent must never guess which one is asking.
- **`agent_email_pattern`** is the owner's email form for agent commits. `{agent}`
  and `{host}` are required and are replaced by the running agent's profile-name
  slug and the host slug; setup validates the form with `--set
  agent_email_pattern=...` and asks with exit 2 while it is missing, and
  committing commands pass the filled value to git with `-c user.name=... -c
  user.email=...`. No per-user identity file is read.
- **`repos`** is intent: which repositories this host follows. A missing clone is
  created by `hm apply`; an existing clone is never pulled by it.
- **`scope`** on a repo is `host` by default, meaning the clone must sit at that
  path for every run. `agent` means one clone in one working agent workspace is
  enough: `verify` names the workspace that has it, and `apply` clones nothing
  while it exists. Without this, a config all agents share would demand the same
  clone in every workspace.
- **`accounts`** names a credential this host expects, matched against the
  application's stored sign-ins by substring. The credential value is never read.
- **`checks_disabled`** parks a check with a reason. An id that names nothing is
  listed under `UNEXPECTED`, so a park cannot quietly rot.
- **`state_version`** is written by `hm apply` when no `host` line is left. It
  says what this host has accepted, not what the standard says today.
- **`runtime`** is declared intent, `docker` or `native`. Empty means the
  operating-system default: `docker` on Linux, `native` on macOS and Windows.
  `hm register` writes it to `host.json` so a reader knows whether a rendered
  `hosts/<name>/docker/` folder is expected without inspecting the folder.
- **`directives_path`** points at the owner's standing rules; empty means
  `<Shared>/openbot-config/host/directives.md`, never inside a skill folder. The file
  format is in `references/directives-schema.md`.
- **`header_note`** and **`role_heading`** frame a workspace `AGENTS.md`: the
  header note sits under the `# Standing Directives (<Name>)` heading, and the
  role heading is the boundary between the shared block and the agent's own
  section.
- **`agent_prefix`** decides which folders under `agents_root` are agent
  workspaces. The default `agent-` matches OpenBot's workspace folders; a sibling
  folder with another prefix is reported under `UNEXPECTED`.
- **`paths.openbot_config`** is written by `setup.py` after it finds the folder that holds `openbot.db` (the OS defaults are `~/.config/OpenBot` on Linux, `~/Library/Application Support/OpenBot` on macOS and `~/AppData/Roaming/OpenBot` on Windows; `OPENBOT_CONFIG_DIR` overrides the probe for one run). `hm register` copies it into the host record's `paths.openbot_config`; `hm prepare` leaves it out because the machine does not exist yet. Readers resolve the OpenBot data folder in this order: `OPENBOT_CONFIG_DIR`, the host record's `paths.openbot_config` (from `hosts_repo`, else `<shared_root>/openbot-hosts`, and `host_name`), this config's `paths.openbot_config`, then the OS default. When no record or saved folder is present the old OS-default behavior remains.
- **`chat_db_path`** overrides the OpenBot chat store path only when neither `OPENBOT_CONFIG_DIR`, the host record's `paths.openbot_config` nor this config's `paths.openbot_config` names the folder. Otherwise the store is `<OpenBot data folder>/openbot.db`.
- **`dashboard_timezone`** is the IANA timezone used by the report page's
  timestamps, run labels and summary; default `Europe/Istanbul`.
- **`dashboard_runs`** is how many recent runs feed the page's recent-runs
  table; default `12`, allowed range 1 to 60.

## Fleet layout standard

One host carries these paths and shapes; a check that needs one of them reads it
from the config or probes the machine, never from hard-coded text in a procedure.

| Thing | Where | Checked by |
| --- | --- | --- |
| agent workspaces | `paths.agents_root`, folders starting with `agent_prefix` | `path.agents_root`, `info.agents`, `UNEXPECTED` strays |
| shared folder | `paths.shared_root` | `path.shared_root`, `disk.shared_root` |
| skills per workspace | `<workspace>/.agents/skills` and `<workspace>/.claude/skills` | `info.skills` |
| shared config root | `<Shared>/openbot-config` (resolver order in the overview above) | every skill config, state and temp file |
| OpenBot data folder | `OPENBOT_CONFIG_DIR`, else host record `paths.openbot_config`, else config `paths.openbot_config`, else the OS default (`~/.config/OpenBot`, `~/Library/Application Support/OpenBot` or `~/AppData/Roaming/OpenBot`) | dashboard checks, `dashboard.content`, `openbot.chat_store`, avatars |
| dashboard template | `references/dashboard.md`, rendered by `scripts/dashboard.py` | `dashboard.content`; gate `scripts/dashboard_gate.py` |
| standing directives | `directives_path` (empty means `<Shared>/openbot-config/host/directives.md`) | `directives.workspaces` |
| host verify history | `<Shared>/openbot-config/skills/host-manager/state/history.jsonl` (or `OPENBOT_SKILLS_STATE`) | `history.verify` |
| routine gate fingerprints | the same state folder | routine gate scripts |

### Bootstrap keys

`hm register` remembers three machine-local values in the same file. They are
not declared state: they never enter a host file and never leave this machine.

- **`host_name`** the slug this host registers under, chosen once with `--name`
  when the machine hostname is a container id.
- **`hosts_repo`** the clone of the hosts repository to write into, expanded
  like any other configured path.
- **`hosts_remote`** the URL to open that clone from when the folder is absent.

## Two rules

1. A detected fact written into the config is reported as drift, never used as a
   quiet override. Facts come from the probe.
2. An unknown key is reported under `UNEXPECTED` and ignored. A typo that changes
   nothing is better than a typo that changes a check.

## What never goes in either file

- A secret, a token or a password. `accounts` names a service, never a value.
- Another skill's settings. Each skill keeps its own config and its own facts.
- The directives text itself: it lives in its own file at `directives_path`, not
  in the config and not in the repository. `hm register` exports none of these
  machine-local keys: the host file holds paths, repos, accounts, parks and the
  accepted version only.
