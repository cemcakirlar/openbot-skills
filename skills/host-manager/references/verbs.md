# The commands

One declared state, five verbs, and an exit code that a routine can read
without parsing prose.

| Command | Writes | Exit 0 | Exit 1 |
|---|---|---|---|
| `hm provision` | declared paths, declared clones, the pointer | every declared path exists and every clone is present | a path or a clone failed |
| `hm update` | the configured clones only | every clone fetched | a clone is missing or its fetch failed |
| `hm verify` | one history record, nothing on the host | nothing differs | at least one line under `DRIFT` |
| `hm apply` | folders, clones, the config | nothing differs after the run | a line still differs |
| `hm hosts-check` | nothing | every host file is valid | at least one file is invalid |

## `hm provision`

```bash
bin/hm provision --repo ~/openbot-hosts            # this machine's host folder
bin/hm provision --repo https://… --host harem     # clone the repo, then build
bin/hm provision --repo ~/openbot-hosts --dry-run  # plan only
```

Reads `hosts/<name>/host.json`, creates the declared paths, clones the declared
repos, and writes the pointer at `~/.config/openbot-skills/host-manager.host`.
The host name is this machine's hostname unless `--host` names another folder. A
remote passed to `--repo` is cloned into `--into`, default `~/openbot-hosts`.

Second run: every path reports `kept`, every clone reports `left … alone`. The
pointer is written only when nothing failed, because a half-built machine must not
claim to be declared.

`hosts/_template/` is skipped everywhere: a folder starting with `_` is not a host.

## `hm update`

```bash
bin/hm update
```

Fetches each configured clone and reports how far it stands from its upstream.
It never merges, never pulls, never resets: a local commit that a pull would
disturb is a decision for the owner. Run it before `verify` when the declared
state may have moved, because a stale clone makes yesterday's answer look right.

No config, no repositories: prints one line and exits 0, because there is
nothing declared to refresh.

An agent-scoped repo with no clone in this workspace and a clone in another one
prints `no clone in this agent workspace, nothing to fetch here` and exits 0.
One clone is enough for the host, and a fetch into somebody else's working tree
is not this command's job.

## `hm verify`

```bash
bin/hm verify
bin/hm verify --json
bin/hm verify --no-record     # read the host, keep no record of the run
```

Reads the declared state, the config, and the machine, then prints three
sections:

- **DECLARED** what the state asks for and the host has, with the value found.
- **DRIFT** what differs, the lane that owns it, and the command that closes it.
- **UNEXPECTED** what nobody declared: an unknown config key, a parked check that
  names nothing, a folder in the agents root that is not an agent workspace.

The host is not touched, not even a `.pyc`. The answer is appended to one
history file, so the last run can be read later without probing again:

```text
~/.local/state/openbot-skills/host-manager/history.jsonl
```

One line per run, and one record is the `--json` payload plus two fields:

```json
{"recorded_at": "2026-12-14T00:21:00Z", "host": "builder-1", "status": "ok", "exit": 0,
 "declared_version": 3, "accepted_version": 3, "counts": {"ok": 14, "drift": 0, "unexpected": 1},
 "declared": [], "drift": [], "unexpected": []}
```

- **Append-only**, last 200 records kept. The folder takes `XDG_STATE_HOME`, and
  `OPENBOT_SKILLS_STATE` overrides it.
- **Outside the skill folder**, so a new revision never erases last week.
- **`--dry-run` also records nothing**, and `--no-record` is the explicit form.
- **A failure to write is a line, not a crash**: the exit code still says what
  the checks found, because a lost record is not a wrong host.
- **A routine reads `--json` and needs no prose**: `status`, `exit`, `counts`,
  and one record per line. The history file answers the same question for a
  dashboard, a trend or "what did it say on Tuesday".

## `hm apply`

```bash
bin/hm apply
bin/hm apply --dry-run
```

Closes every `host` line and leaves every `owner` line alone.

- A missing folder is created.
- A missing repository is cloned from its configured remote. An existing folder
  that is not a clone is reported and left untouched.
- A missing config is written from the probe, with the documented defaults.
- When no `host` line is left, `state_version` is set to the declared version.

`owner` lines are never closed here, because installing a system package or
signing in to an account is a person's act. The line says what to run.

A second run finds nothing to change, prints `no change`, and exits with the same
code `verify` would give, so a routine can loop on it safely.

## `hm hosts-check`

```bash
bin/hm hosts-check --repo ~/openbot-hosts
```

Validates every `hosts/<name>/host.json` without reading the machine it runs on,
so it fits a pre-commit hook or CI. It names the file and the field: an unknown
key, a missing block, a repo without a remote, a duplicate id, an unpaired
`{me_folder}`, a folder whose name disagrees with its `host` value. One invalid
file exits 1; the other hosts still print their own line, so a single commit does
not hide the rest.
