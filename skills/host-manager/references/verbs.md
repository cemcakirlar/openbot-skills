# The commands

One declared state, eight verbs, and an exit code that a routine can read
without parsing prose.

| Command | Writes | Exit 0 | Exit 1 | Exit 2 | Exit 3 |
|---|---|---|---|---|---|
| `hm update` | the configured clones only | every clone fetched | a clone is missing or its fetch failed | no or incomplete config | not used |
| `hm verify` | one history record, nothing on the host | nothing differs | error or bad usage | no or incomplete config | at least one line under `DRIFT` |
| `hm apply` | folders, clones, standing directives blocks; `state_version` in an existing config | nothing differs after the run | failed action or bad usage | no or incomplete config | a line still differs |
| `hm register` | one host file in a hosts repository clone, plus the bootstrap keys | the file is registered or already current | refused, the push failed, or bad usage | no or incomplete config | not used |
| `hm agents sync` | hosts/<name>/agents/ in a hosts repository clone | the folder is current or was just synced | refused, secret guard, failed commit or push, or bad usage | no or incomplete config | not used |
| `hm agents check` | nothing | the folder matches this machine | error or bad usage | no or incomplete config | the folder differs from this machine |
| `hm prepare` | `hosts/<name>/host.json` and, for a docker host, `hosts/<name>/docker/` in a hosts repository clone | the host folder is prepared or already current | refused, template error, failed commit or push, or bad usage | no or incomplete config | not used |
| `hm docker render` | `hosts/<name>/docker/` in a hosts repository clone | the folder matches a fresh render, or was just written | refused, template error, failed commit or push, or bad usage | no or incomplete config | not used |
| `hm docker check` | nothing | every host matches its declaration | template or repository error, or bad usage | no or incomplete config | a rendered folder differs or a native host carries one |
| `hm onboard` | nothing | the four values are filled and the README section is named | bad host slug or missing `hosts_remote` | no or incomplete config or no host name | not used |

## `hm update`

```bash
bin/hm update
```

Fetches each configured clone and reports how far it stands from its upstream.
It never merges, never pulls, never resets: a local commit that a pull would
disturb is a decision for the owner. Run it before `verify` when the declared
state may have moved, because a stale clone makes yesterday's answer look right.

With a config and no repositories it prints one line and exits 0, because there
is nothing declared to refresh. No config stops with exit 2 and the setup
command.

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

Two declared checks deserve a word:

- **`directives.workspaces`** compares each workspace `AGENTS.md` block with the
  file at `directives_path`. It is ok when every block matches (`in-sync`) or no
  workspace exists yet. `all-follow-older` (one identical older block everywhere)
  and `needs-block` (a workspace carry no block and has one clear role section)
  are `host` lane drift closed by `hm apply`. `split` (workspaces disagree) and
  `broken` (missing `AGENTS.md`, lost or doubled boundary, unnamed role heading)
  are `owner` lane drift: `hm apply` writes nothing until the owner settles which
  text is right or fixes the file by hand.
- **`openbot.chat_store`** opens the local chat store read-only and checks that
  `projection_agents`, `projection_threads` and `projection_thread_messages`
  exist. A missing store or table is `owner` lane drift; the path comes from
  `chat_db_path`, else `<OpenBot config folder>/openbot.db`.
- **`dashboard.content`** checks the report page against the generator
  template in `references/dashboard.md`. It is separate from the exact-title
  page check above: the page must carry the v2 HTML layout and the result
  fingerprint of the last verify record. Dashboard cards are not declared or
  checked. The check only reads OpenBot's store; it never rewrites the page.

The report page has its own generator:

```bash
python3 scripts/dashboard.py all      # title, page and fingerprint as JSON
python3 scripts/dashboard.py page     # HTML for dashboard_page write
```

`scripts/dashboard_gate.py` runs before the page-refresh routine, compares the
page marker with the last result fingerprint, and prints `{"wakeAgent": false}`
while the page is current. The fingerprint covers the verdict, counts, versions,
host, unexpected lines and each row's `id`, `status`, `lane` and `fix`; it
ignores `recorded_at` and per-check `detail` text, so a repeated clean verify
with a new message or record count leaves the page current. It stores the last
checked fingerprint in `dashboard-gate.json` in the skill state folder. The
routine procedure is `references/routines/dashboard-refresh.md`.

The host is not touched, not even a `.pyc`. The answer is appended to one
history file, so the last run can be read later without probing again:

```text
<Shared>/openbot-config/skills/host-manager/state/history.jsonl
```

One line per run, and one record is the `--json` payload plus two fields:

```json
{"recorded_at": "2026-12-14T00:21:00Z", "host": "builder-1", "status": "ok", "exit": 0,
 "declared_version": 3, "accepted_version": 3, "counts": {"ok": 14, "drift": 0, "unexpected": 1},
 "declared": [], "drift": [], "unexpected": []}
```

- **Append-only**, last 200 records kept. The folder comes from the shared
  `openbot-config` root, and `OPENBOT_SKILLS_STATE` overrides it explicit for
  tests and maintenance.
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
bin/hm apply --only directives
```

Closes every `host` line and leaves every `owner` line alone.

- A missing folder is created.
- A missing repository is cloned from its configured remote. An existing folder
  that is not a clone is reported and left untouched. An agent-scoped repository
  is checked by the `repo-workspace-gate` sibling first and is cloned only at
  the agent's own `developer/<repo>` path.
- A `directives.workspaces` `host` line is closed by carrying the owner's block:
  an `all-follow-older` fleet gets the block replaced in place, a `needs-block`
  workspace gets the header and block inserted above its single role section. A
  `split` or `broken` shape is left untouched.
- `--only directives` closes that group alone and exits 0 when the directives
  now agree, so the weekly sync routine never touches folders or clones.
- A missing config is setup work: `apply` exits 2 and names `scripts/setup.py`,
  which writes it from the probe. `apply` never writes the config itself.
- When no `host` line is left, `state_version` is set to the declared version.

`owner` lines are never closed here by `hm apply`, because installing a tool,
choosing policy or signing in is not automatic application. The lane is not a
stop sign: after `hm apply`, the agent tries every owner-lane fix that needs no
`sudo`, no secret and no owner decision, following `references/owner-fixes.md`,
then runs `hm verify` again. Only genuine blockers go to the owner, with the
exact failing command and error.

A second run finds nothing to change, prints `no change`, and exits with the same
code `verify` would give (3 while an owner line remains, 0 when clean), so a
routine can loop on it safely.

## `hm prepare`

```bash
bin/hm prepare --host test01         # declare a new host, commit host.json + docker folder
bin/hm prepare --host test01 --push  # the same, then open or update one pull request
bin/hm prepare --host test01 --dry-run
bin/hm prepare --host test01 --force # overwrite a differing host.json
bin/hm prepare --host test01 --os linux --runtime docker --agents-root ~/OpenBot/Agents --shared-root ~/OpenBot/Shared
```

The pre-registration path for a host that cannot run `hm register` yet. It
writes the empty first state of `hosts/<name>/host.json` (`schema 3`, no repos,
accounts or parked checks) and, when `runtime` is `docker`, renders
`hosts/<name>/docker/` from `templates/docker/` in the same call. Both land in
one commit, `hosts: prepare <name>`. `--push` publishes that commit on
`<host>/prepare`. See Publishing with `--push`.

- `--host <name>` is required: the target is a new host, never this machine's
  hostname guessed from a container id.
- `--os` defaults to this machine's platform, `--runtime` to `docker` on Linux
  and `native` elsewhere. A `native` host writes only `host.json` and refuses
  an existing docker folder.
- `paths` come from this machine's config as written unless `--agents-root`
  and `--shared-root` override them; `state_version` defaults to the shipped
  declared-state version unless `--state-version` overrides it.
- The document is checked against the clone's schema before anything is
  written. A differing existing `host.json` is shown as a diff and refused
  until `--force`; same content prints `already prepared, no change`.
- The rendered docker folder matches a fresh `hm docker render --host <name>`,
  so `hm docker check` is clean right after. Once the real machine runs
  `hm register`, it confirms this file or reports the difference.

## `hm register`

```bash
bin/hm register                      # export this host, commit one file, keep it local
bin/hm register --push               # the same, then open or update one pull request
bin/hm register --name demo-host        # the slug to write, when the hostname is no name
bin/hm register --repo <path>        # the clone to write into
bin/hm register --remote <url>       # open that clone from this remote, when it is absent
bin/hm register --dry-run            # print the file, write nothing
bin/hm register --force              # write over a registered file that differs
```

One direction: the machine exports what it declares into `hosts/<name>/host.json`
in a clone of the hosts repository. No other host file is read, nothing is
scanned, no folder is created for a host that is not asking. The reverse flow,
building a machine from a file, is the repository's own business.

The file is built from the config, one field at a time, and nothing else:

| Host file | Comes from |
|---|---|
| `schema` | `3` (schema 2 records are still accepted) |
| `host` | `--name`, else `host_name` in the config, else the machine hostname |
| `os` | the running platform: `linux`, `macos` or `windows` |
| `runtime` | `runtime` in the config (`docker` or `native`); empty means `docker` on Linux and `native` on macOS and Windows |
| `paths` | the two config paths, as written, `~` kept |
| `repos` | the config repos, fields `id`, `path`, `remote`, `scope` |
| `accounts` | the config accounts, fields `id`, `match`, `lane` |
| `checks_disabled` | the config parks, fields `id`, `reason` |
| `state_version` | the version this host accepted, not the standard's version |

`os` and `runtime` make the host's shape deterministic in the repository. A
`runtime: docker` host carries a rendered `hosts/<name>/docker/` folder; a
`native` host, such as a Windows or macOS install, keeps only `host.json`.
An unsupported operating system is refused before anything is written.

Before anything is written the document is checked against the schema that lives
in the same clone: required keys, `additionalProperties`, patterns, enums and
minimums. A file that leaves the contract is printed one line per problem and
nothing is written, because a record nobody can check is not a record.

- **Same content again** prints `already registered, no change` and exits 0, so a
  routine can run it on a schedule.
- **Different content** prints one line per changed key, `key: old -> new`, and
  exits 1. `--force` writes this version; nothing overwrites a registered file
  quietly.
- **`{me_folder}`** in a path is written out as the token, so an agent-scoped
  clone stays a rule for every workspace instead of one agent's fixed path.
- **The commit** carries one path, `hosts: register <name>`, so unrelated work in
  that clone stays out of it.
- **The push** is opt-in and follows Publishing with `--push` below. The branch
  is `<host>/register`. A failure exits 1 and does not push main.
- **Bootstrap keys** are remembered in the config after a successful run, the
  slug, the clone and its remote, so the next run needs no flags.
- **A container hostname** (twelve hex characters) is refused with an instruction
  to pass `--name`: a container id would register a real machine under a name
  nobody recognises.

## `hm docker render` and `hm docker check`

```bash
bin/hm docker render --host demo-host          # write hosts/demo-host/docker/ from templates/docker
bin/hm docker render --host demo-host --dry-run
bin/hm docker render --host demo-host --push   # open or update one pull request
bin/hm docker check                         # every host in the clone
bin/hm docker check --host demo-host
```

`render` reads `templates/docker/` from the clone (`--repo`, else `hosts_repo` in
the config, else `<shared_root>/openbot-hosts`). The host's own
`hosts/<name>/host.json` must exist and declare `runtime: docker`; a native host
is refused, and so is a host that has not registered. `--host` defaults to
`host_name` in the config, then the machine hostname, and refuses a container id.

- **Only the template decides the output.** Every top-level file under
  `templates/docker/` except `names.json` and `README.md` is rendered as UTF-8
  text; subfolders are refused. Each `{{key}}` comes from `names.json` defaults
  after replacing `{{host}}` with the slug, and `{{host}}` itself is available.
  There is no per-host override in `host.json` yet. An unknown placeholder or an
  unsafe name stops the run with exit 1 before anything is written.
- **A fixed header comes first.** Each rendered file starts with two comment
  lines naming the host and the source template, with no timestamp, so the same
  template and host always produce the same bytes.
- **The folder is a mirror.** A missing file is written, a differing file is
  updated, and an extra file under `hosts/<name>/docker/` is removed. A subfolder
  there is refused and named, never deleted. When everything already matches the
  output is `already rendered, no change` and no commit is made.
- **The commit carries one folder**, `hosts: render docker for <name>`, and is
  created only when tracked files changed. `--push` publishes it on
  `<host>/docker`. See Publishing with `--push`. `--dry-run` prints the plan
  and writes nothing.
- **`check` never writes.** It renders every docker host in memory and compares
  file for file: a missing folder, missing file, out-of-date file, unexpected
  file or subfolder is one drift line. A native host that carries a `docker/`
  folder is drift too, and one with only `host.json` is ok. It exits 0 when clean
  and 3 when anything differs. The template folder is validated first, so a
  broken `names.json` or missing template is exit 1, not drift.
- **Retired artifacts are refused first.** Both commands validate every
  rendered template before planning: a fixed `container_name` without a
  `{{...}}` placeholder, any `trigger` file, block or reference, and any
  `desk/serve.sh` hook fail with one line naming the file and the retired token.

## `hm onboard`

```bash
bin/hm onboard --host demo-host        # print the four values for that slug
bin/hm onboard                         # use host_name from the config
bin/hm onboard --host demo-host --hosts-remote https://example.com/hosts.git
```

Prints the values a configured host already knows, for an agent following
"First clone on an OpenBot host" in the repository README: the host slug, the
config path, the shared root, and the hosts repository remote, plus the
repository name taken from that remote. It does not print the steps. The
values come from `--host` or `host_name` and this host's config. A container
id or an empty `hosts_remote` is refused, and the command writes nothing.

## Failure paths, one command at a time

| Situation | `update` | `verify` | `apply` | `register` |
|---|---|---|---|---|
| no config | setup command, exit 2 | setup command, exit 2 | setup command, exit 2 | setup command, exit 2 |
| a tool missing | reported when its clone needs it | under `owner` with the fix; agent tries the user-level install from `references/owner-fixes.md` and re-verifies | left alone | not touched |
| a clone unfetchable | exit 1, names the clone | that repo line is drift | left alone | not touched |
| an unknown config key | ignored | under `UNEXPECTED` | ignored | not exported |
| no hosts repository | not touched | not touched | not touched | names the path and `--remote` |
| no schema in the clone | not touched | not touched | not touched | names the missing file, writes nothing |
| publishing with --push failed | not applicable | not applicable | not applicable | no pull request, exit 1; main is not pushed |
| directives missing or empty scaffold | not touched | drift under `owner` with the `--directives empty` or `--directives sample:<name>` command | left alone | not exported |
| directives split or broken | not touched | drift under `owner`, names the workspace | left alone | not exported |
| directives older or missing block | not touched | drift under `host`, fix `hm apply` | block carried or inserted | not exported |
| chat store missing | not touched | drift under `owner`, names the path | left alone | not exported |
| dashboard template or page stale | not touched | `dashboard.content` drift, lists the problem | left alone | not exported |

`hm docker render` exits 2 without config, 1 on a native host, a missing host
file, a template error or a failed push; `hm docker check` exits 1 on the same
template or repository errors and 3 on any drift line.

## Commit identity

Every command that commits (`register`, `prepare`, `docker render`, `agents
sync`) signs its commit with the running agent's profile name and an email
built from `agent_email_pattern`: `{agent}` is the profile name slugged and
`{host}` is the host slug. The values are passed to git as
`-c user.name=... -c user.email=...`; `~/.gitconfig.d`, a repository-local
identity and the global git identity are neither read nor written. The same
two `-c` values sign the rebase inside `--push` and a manual commit by the
agent. The author already on the commit stays.

A missing or invalid `agent_email_pattern` exits 2 with the
`scripts/setup.py --set agent_email_pattern=...` command before anything is
written. A missing profile for the running agent, or a missing host slug in
`agents sync`, exits 1. The running agent is found from `OPENBOT_AGENT_ID` or
the skill path inside its workspace folder, and its profile name is read from
the OpenBot store.

## `hm agents`

```bash
bin/hm agents sync             # write hosts/<name>/agents/, commit locally
bin/hm agents sync --push      # the same, then open or update one pull request
bin/hm agents sync --dry-run   # print the plan, write nothing
bin/hm agents check            # compare only, exit 3 on drift
```

Copies this host's agent workspaces into `hosts/<name>/agents/<slug>/` of the
hosts repository clone: `AGENTS.md`, `_my_agent_notes.md`, `setup.json`,
`skills-lock.json`, `avatar.<ext>` when the profile carries one, and `scripts/`.
The profile is read from the OpenBot store read-only with a fixed field list;
workspace files come from disk. An agent without a workspace or a profile record
is skipped with a warning. `agents/.sync-manifest.json` records one sha256 per
tracked file. The command reads no other host folder and never touches
`host.json` or `docker/`. Names come from the same config keys as `register`:
`host_name`, `hosts_repo`, `hosts_remote`; `paths.openbot_config` is exported as
`paths.openbot_config` in the host record and omitted when setup found no
`openbot.db` folder.

Files are compared byte for byte before anything is written. A run with no
change prints `in sync: nothing to write or remove` and makes no commit. A
secret-looking file name or token stops the run with exit 1 before any write.
`--push` publishes the commit on `<host>/agents`. See Publishing with `--push`.
The commit is scoped to `hosts/<name>/agents/` alone, and signs with the
running agent's identity from the Commit identity section above.

## Publishing with `--push`

`register`, `prepare`, `docker render` and `agents sync` commit locally either
way. `--push` does not push `main`. It moves that commit onto `<host>/<topic>`
(`register`, `prepare`, `docker` or `agents`), fetches `origin/main`, and
rebases the branch onto it. Two hosts never share a branch.

`scripts/doctor.py` in the hosts clone then runs on that commit. A missing
doctor or a failing one prints the failure, pushes nothing and exits 1. The
commit stays on the local branch. The working tree does not keep this topic's
new files, so the next run still sees the drift.

A green doctor pushes `<host>/<topic>` only. An open pull request for that
branch has its body updated; a second one is not opened. The body starts with
`from:<agent>@<host>` taken from the running agent's name. Nothing is merged.
A rejected update of that branch rebases onto `origin/main` once and retries
with `--force-with-lease` for that branch only.

No file difference still prints `in sync` or `already ... no change` and does
not open a request. Without `--push` the commit stays local. Other uncommitted
changes outside that host's published files stop the publish and leave the
commit local.
