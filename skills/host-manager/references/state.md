# Declared state and host config

Two places, and no fact lives in both of them.

| Place | Lives | Holds | Written by |
|---|---|---|---|
| `state/declared.json` | inside the skill | the standard: kinds, thresholds, lanes, a version | the skill's revision |
| `~/.config/openbot-skills/host-manager.json` | the host | the intent: paths, repos, accounts, parked checks, the accepted version, and where this host registers itself | `scripts/setup.py` on a first run, `hm apply` for `state_version`, `hm register` for the bootstrap keys |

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
  "dashboard": [{"id": "dashboard.card.drift", "kind": "card", "title": "Host verify · drift", "lane": "owner", "fix": "..."}],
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
- **`dashboard`** names a card or a report page by its **exact title**, read from
  the OpenBot dashboard store. `kind` is `card` or `page`. A title that no longer
  exists is drift, so a rename shows up instead of passing quietly.
- **`history`** names the last verify run and its `max_age_hours`. Set it a day
  above the routine interval: a weekly check that stops firing should surface
  before the second week.
- **`version`** goes up when a requirement is added, changed or dropped. A host
  that carries an older accepted version is behind, and one `hm apply` closes it.

## Host config

```json
{
  "paths": {"agents_root": "~/OpenBot/Agents", "shared_root": "~/OpenBot/Shared"},
  "repos": [
    {"id": "repo.example", "path": "{shared_root}/example", "remote": "https://example.com/example.git"},
    {"id": "repo.agent-example", "path": "{agents_root}/{me_folder}/developer/example", "remote": "https://example.com/example.git", "scope": "agent"}
  ],
  "accounts": [{"id": "account.example", "match": "example", "lane": "owner"}],
  "checks_disabled": [{"id": "tool.gh", "reason": "this host never talks to GitHub"}],
  "state_version": 1
}
```

- **`paths`** may use `~`. `{shared_root}` and the other path keys are available
  inside `repos[].path`, and so is `{me_folder}`.
- **`{me_folder}`** is the name of the agent workspace the running copy of this
  skill sits in. It is filled only when that copy lives under `agents_root`;
  otherwise the line is `unverified` with the reason, because a config read by
  every agent must never guess which one is asking.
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
