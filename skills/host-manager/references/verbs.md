# The three commands

One declared state, three verbs, and an exit code that a routine can read
without parsing prose.

| Command | Writes | Exit 0 | Exit 1 |
|---|---|---|---|
| `hm update` | the configured clones only | every clone fetched | a clone is missing or its fetch failed |
| `hm verify` | nothing at all | nothing differs | at least one line under `DRIFT` |
| `hm apply` | folders, clones, the config | nothing differs after the run | a line still differs |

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

## `hm verify`

```bash
bin/hm verify
bin/hm verify --json
```

Reads the declared state, the config, and the machine, then prints three
sections:

- **DECLARED** what the state asks for and the host has, with the value found.
- **DRIFT** what differs, the lane that owns it, and the command that closes it.
- **UNEXPECTED** what nobody declared: an unknown config key, a parked check that
  names nothing, a folder in the agents root that is not an agent workspace.

Nothing is written, not even a `.pyc`. A routine reads `--json` and needs no
prose: `status`, `exit`, `counts`, and one record per line.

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
