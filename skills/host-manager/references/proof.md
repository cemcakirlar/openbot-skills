# Proof runs

Evidence that the three commands behave as the front page says. Output is
trimmed to the lines that matter; nothing here is a summary of a run that did
not happen.

## 1. A bare folder, no config, isolated shared root

`OPENBOT_SKILLS_HOME` points the resolver at an empty `openbot-config` folder and
`HOME` at an empty home, so no real host config is read. Every command stops at
the setup gate before it probes or writes anything:

```text
$ HOME=<empty dir> OPENBOT_SKILLS_HOME=<empty dir>/openbot-config bin/hm verify --no-record
host-manager verify
  no config on this machine: <empty dir>/openbot-config/skills/host-manager/config.json
  run python3 scripts/setup.py once, then verify again

exit 2

$ HOME=<empty dir> OPENBOT_SKILLS_HOME=<empty dir>/openbot-config bin/hm update
update: no config at <empty dir>/openbot-config/skills/host-manager/config.json; run: python3 scripts/setup.py once
exit 2

$ HOME=<empty dir> OPENBOT_SKILLS_HOME=<empty dir>/openbot-config bin/hm apply --dry-run
host-manager apply
  no config on this machine: <empty dir>/openbot-config/skills/host-manager/config.json
  run python3 scripts/setup.py once, then apply again

exit 2
```

`setup.py` writes the config from the probe, then verify reports the bare
fixture as drift:

```text
$ HOME=<empty dir> OPENBOT_SKILLS_HOME=<empty dir>/openbot-config python3 scripts/setup.py
configured <empty dir>/openbot-config/skills/host-manager/config.json
  agents root   <empty dir>/OpenBot/Agents
  shared root   <empty dir>/OpenBot/Shared
  chat store    not found; hm verify names the missing store
  runtime       docker
  directives    not written yet at <empty dir>/openbot-config/host/directives.md
ASK: standing directives are not written. Start with an empty scaffold or copy a sample (household)? Run `python3 scripts/setup.py --directives empty` or `python3 scripts/setup.py --directives sample:<name>`.
exit 2

$ HOME=<empty dir> OPENBOT_SKILLS_HOME=<empty dir>/openbot-config python3 scripts/setup.py --directives empty
configured <empty dir>/openbot-config/skills/host-manager/config.json
  ...
  runtime       docker
  directives    created <empty dir>/openbot-config/host/directives.md (empty scaffold)
next: bin/hm apply

$ HOME=<empty dir> OPENBOT_SKILLS_HOME=<empty dir>/openbot-config bin/hm verify
host-manager verify: declared v7, this host accepted v0
DECLARED
  tool.python3      3.12.3
  ...
DRIFT
  path.agents_root         <empty dir>/OpenBot/Agents    -> host
                           fix: hm apply creates the folder, or set it in the config
  path.shared_root         <empty dir>/OpenBot/Shared    -> host
                           fix: hm apply creates the folder, or set it in the config
  directives.workspaces    empty directives scaffold at <empty dir>/openbot-config/host/directives.md (no rules written)  -> owner
                           fix: write the owner's rules or choose a sample with scripts/setup.py --directives sample:<name>, then run hm apply
  openbot.chat_store       no chat store at <empty dir>/.config/OpenBot/openbot.db  -> owner
                           fix: start OpenBot once so it creates openbot.db, or set chat_db_path in the host config with scripts/setup.py
  dashboard.page.last_run  no OpenBot dashboard store at <empty dir>/.config/OpenBot/...  -> owner
  dashboard.content        no OpenBot dashboard store at <empty dir>/.config/OpenBot/...  -> owner
                           fix: start OpenBot once, then create the report page
  history.verify           no verify run recorded  -> owner
                           fix: run hm verify, or check that the weekly routine still fires
UNEXPECTED
  none

recorded <empty dir>/openbot-config/skills/host-manager/state/history.jsonl
exit 3
```

Besides the config and manifest it writes under
`<empty dir>/openbot-config/skills/host-manager/`, `--directives empty` creates
only `<empty dir>/openbot-config/host/directives.md` as the owner chose. The
verify run wrote exactly one more file, the history line under
`<empty dir>/openbot-config/skills/host-manager/state/`. Nothing else appears,
not even a `.pyc`. `bin/hm verify --no-record` on the same configured root wrote
0 files.

## 2. `apply` on a fixture, then `apply` again

```text
$ bin/hm apply
host-manager apply
  created <home>/OpenBot/Agents
  created <home>/OpenBot/Shared

DECLARED
  ...
  history.verify           1 records, last 0.0h ago (exit 3)
DRIFT
  directives.workspaces    empty directives scaffold at <home>/openbot-config/host/directives.md (no rules written)  -> owner
  openbot.chat_store       no chat store at <home>/.config/OpenBot/openbot.db  -> owner
  dashboard.page.last_run  no OpenBot dashboard store at <home>/.config/OpenBot/...  -> owner
  dashboard.content        no OpenBot dashboard store at <home>/.config/OpenBot/...  -> owner
UNEXPECTED
  none
4 item(s) need the owner, listed under DRIFT

exit 3

$ bin/hm apply
host-manager apply
  nothing to change
...
no change
4 item(s) need the owner, listed under DRIFT
exit 3
```

`state_version` in the config went from 0 to 7 after the first run, which is the
declared version this host now carries. The second run closes nothing and still
exits 3 on a bare fixture, because the directives file, the chat store, the
report page and the dashboard content check need an owner choice or an
agent-side fix outside `hm apply`. On this machine, where those exist, the same
second run prints `no change` and exits 0; section 5 is that run.

## 3. A declared item disappears

```text
$ rm -rf <home>/OpenBot/Agents
$ bin/hm verify
DRIFT
  path.agents_root  <home>/OpenBot/Agents  -> host
                    fix: hm apply creates the folder, or set it in the config
exit 3

$ bin/hm apply
  created <home>/OpenBot/Agents
```

## 4. `update` on four clone states

```text
clone with no local commit   repo.demo  fetched, no local commit yet, upstream is origin/main
clone up to date             repo.demo  fetched, 0 behind and 0 ahead of origin/main
clone one commit behind      repo.demo  fetched, 1 behind and 0 ahead of origin/main
broken origin                repo.demo  fetch failed: fatal: '<path>' does not appear to be a git repository
config says another remote   repo.demo  config says <a> but the clone uses <b>
```

The last two exit 1 and name the clone, because a network or intent fault must
not read as "the host is up to date".

## 5. This machine, the one the skill was written on

```text
$ bin/hm verify --no-record
host-manager verify: declared v7, this host accepted v7
DECLARED
  tool.python3             3.12.3
  tool.node                26.15.0
  tool.git                 2.43.0
  tool.pnpm                present
  tool.gh                  present
  path.agents_root         <agents root>
  path.shared_root         <shared root>
  disk.shared_root         128.3 GB free
  info.agents              6 agent workspaces
  info.skills              346 installed skill copies
  directives.workspaces    one block 14e0669e across 6 workspace(s)
  openbot.chat_store       12725 messages at <openbot config folder>/openbot.db
  dashboard.page.last_run  page 62569a95 present
  dashboard.content        page result 32750c490802f8b8 is current
  history.verify           51 records, last 0.0h ago (exit 0)
  repo.openbot-skills      main
DRIFT
  none
UNEXPECTED
  none
exit 0
```

`rsync` and `sqlite3` were dropped from the declared state after the first run:
the machine never needed either, and a required line nobody acts on would wake
the weekly routine with the same two sentences for as long as it stayed.

`openbot-workflow-builder` used to sit under `UNEXPECTED` on every run. The folder
is OpenBot's own: that name is inside the application bundle, and the folder's
`AGENTS.md` describes the assistant that edits the workflow canvas, not an agent
workspace. So the declared state now has `system_folders`, one entry per folder
OpenBot creates under the agents root, each with the reason it is not an agent.
A folder with no entry is still reported, so a real stray one is not hidden, and
an entry without a reason fails the gate instead of becoming a silent exception.

## 6. A repository that one agent keeps

The config is one file per host, so a path can mean "here, in the workspace of
whichever agent is reading this". `{me_folder}` is filled from the location of
the running copy, never from a variable a caller could pass in. Two agent
workspaces, one clone, one declaration:

```text
$ bin/hm verify --no-record          # run from agent-aaa, clone in agent-bbb
  repo.demo                clone lives in agent-bbb
exit 0

$ bin/hm update                      # same workspace, no clone of its own
repo.demo  no clone in this agent workspace, nothing to fetch here
exit 0
```

The clone is removed from every workspace, and the same command now names the
absent path and its clone command:

```text
DRIFT
  repo.demo                <agents root>/agent-aaa/developer/demo  -> host
                           fix: hm apply clones <remote>
exit 3
```

A copy that runs outside the agents root cannot name an agent, so it says so
instead of reading `{me_folder}` as an empty string:

```text
  repo.demo                this copy of the skill runs outside <agents root>, so it cannot name its agent folder  -> host
                           fix: run hm from a copy installed in an agent workspace under the agents root
exit 3
```

`apply` leaves the sibling clone alone rather than filling every workspace:
`repo.demo left alone, one clone is enough for this host`.

## 7. The checks
```text
$ python3 scripts/gate.py
SHAPE OK

$ python3 scripts/selftest.py
selftest: 86 case(s) ok, directives, OpenBot, dashboard, docker and prepare checks

$ python3 scripts/routine_spec.py --selftest
selftest: 6 case(s) ok, 2 spec(s), both shapes read
```

## 8. The history, one line per run

```text
$ bin/hm verify --json > a.json
$ bin/hm verify --json > b.json
$ tail -1 <state>/history.jsonl
{"recorded_at": "...", "host": "...", "status": "ok", ...}

extra fields beyond the payload: ['host', 'recorded_at']
payload identical to --json: True
lines in the file: 2
```

Other paths, all run on this machine:

```text
--no-record on an empty home               0 files written
--dry-run                                  no state folder created
history capped at 3, five appends         3 records kept, the newest three
state folder made unwritable              "history not written: ...", exit unchanged
record 1029h old                          history.verify  over 192h  -> owner
no dashboard store on the host            dashboard.page.last_run and dashboard.content  unverified, fix names the store
page renamed by one word                  dashboard.page.last_run  no page titled '...'
```

The last two are why the title is matched exactly: a renamed page is drift, and a
page that is simply absent is reported with the title somebody declared, not a
guess at what it became.

## 9. `register`, on a throwaway repository

A bare remote, the real `schema/host.schema.json`, an isolated home, and a config
with one repository. Every line below was run against that clone; no fleet
repository was touched.

### What it refuses

```text
$ bin/hm register                      (no config in the isolated home)
  no config on this machine: <home>/openbot-config/skills/host-manager/config.json
  run python3 scripts/setup.py once, then register again
exit 2

$ bin/hm register --name <host> --repo <absent>
no hosts repository at <absent>
clone it there, or pass --remote <url> and this command opens it
exit 1

$ bin/hm register                      (this machine's hostname is a container id)
this machine is named 'e0f1f5f850ed', a container id rather than a host name.
pass one: bin/hm register --name <name>
exit 1

$ bin/hm register --name '<host>!'
  host: '<host>!' does not match ^[a-z0-9][a-z0-9-]{1,30}$
nothing written
exit 1

$ bin/hm register --name <host>        (config repo id 'bad')
  repos[0].id: 'bad' does not match ^repo\.[a-z0-9][a-z0-9.-]*$
nothing written
exit 1

$ bin/hm register --name <host> --repo <clone with schema removed>
  no schema/host.schema.json in <clone>, so there is no shape to check against
exit 1
```

### What it writes, and what it leaves alone

```text
$ bin/hm register --name <host> --dry-run
  exported   repos 1, accounts 0, parked 0, state_version 3
would write  hosts/<host>/host.json
exit 0
files under the clone after the dry run: schema/host.schema.json

$ bin/hm register --name <host>
  exported   repos 1, accounts 0, parked 0, state_version 3
  written    hosts/<host>/host.json
  committed  hosts: register <host>
  pushed     no, the commit stays local; --push sends it
exit 0

$ git -C <clone> log --oneline -1
0491a3d hosts: register <host>

$ bin/hm register --name <host>        (same config again)
already registered, no change
exit 0

$ bin/hm register --name <host>        (an account appeared in the config)
this machine would change its registered host file
  accounts: [] -> [{"id": "account.github", "lane": "owner", "match": "github"}]
refusing to overwrite: --force writes this version
exit 1

$ bin/hm register --name <host> --force
overwriting the registered host file
  accounts: [] -> [{"id": "account.github", "lane": "owner", "match": "github"}]
  written    hosts/<host>/host.json
  committed  hosts: register <host>
exit 0
```

The file itself, from that run:

```json
{
  "schema": 1,
  "host": "<host>",
  "paths": {
    "agents_root": "<home>/OpenBot/Agents",
    "shared_root": "<home>/OpenBot/Shared"
  },
  "repos": [
    {"id": "repo.demo", "path": "{shared_root}/demo", "remote": "https://example.com/demo.git"}
  ],
  "accounts": [],
  "checks_disabled": [],
  "state_version": 3
}
```

`{shared_root}` survived as a token, and so would `{me_folder}`, so the file
describes a rule for every machine rather than one machine's folder.

### Push, including a rejection

```text
$ bin/hm register --name <host> --force --push
  pushed     origin
exit 0
$ git -C <remote> log --oneline -1
3ddf1ac hosts: register <host>

# another clone pushes a commit first, then this host registers again
$ bin/hm register --name <host> --force --push
  written    hosts/<host>/host.json
  committed  hosts: register <host>
  pushed     origin, after one rebase
exit 0
$ git -C <remote> log --oneline -2
a1378c0 hosts: register <host>
3d57128 other: a file
```

### No flags on the second run

The first success writes three bootstrap keys into the config, so the next run
needs none of them:

```text
host_name     "<host>"
hosts_repo    "<home>/OpenBot/Shared/openbot-hosts"
hosts_remote  ""

$ bin/hm register --dry-run
already registered, no change
exit 0
```

### Only a remote, the default path

```text
$ bin/hm register --name builder-1 --remote <remote>
  repo       <home>/OpenBot/Shared/openbot-hosts
  cloned     <remote>
  written    hosts/builder-1/host.json
  committed  hosts: register builder-1
exit 0
default path holds the file: True
```

Nothing was written into the skill folder by any of these runs: the folder held
no `__pycache__` afterwards.

## 10. Standing directives on a fixture

Two fresh workspaces with only a role section, a directives file with one rule,
and `--only directives` closing the gap:

```text
$ bin/hm verify --no-record
  directives.workspaces    2 workspace(s) carry no block: agent-a, agent-b  -> host
                           fix: hm apply carries the owner's block into the workspaces

$ bin/hm apply --only directives
host-manager apply --only directives
  inserted directives in <home>/OpenBot/Agents/agent-a/AGENTS.md
  inserted directives in <home>/OpenBot/Agents/agent-b/AGENTS.md

directives: one block 8b961eff across 2 workspace(s)

exit 0

$ bin/hm apply --only directives
host-manager apply --only directives
  nothing to change

directives: one block 8b961eff across 2 workspace(s)

exit 0
```

The written file starts with the header, then the owner's block, then the role
section that was already there:

```markdown
# Standing Directives (A)

Read this file alongside `_my_agent_notes.md`.

# Test Directives

- One shared rule.

# Role Specifics: A
```

A hand edit in one workspace makes the fleet disagree; verify switches to the
owner lane and `apply` refuses to guess:

```text
$ bin/hm verify --no-record
  directives.workspaces    workspaces disagree: agent-a=8b961eff, agent-b=af00f0b6  -> owner
                           fix: fix the flagged AGENTS.md by hand, or run hm apply when the block can be propagated safely

$ bin/hm apply --only directives
host-manager apply --only directives
  nothing to change

directives: workspaces disagree: agent-a=8b961eff, agent-b=af00f0b6

exit 3
```

`scripts/selftest.py` repeats these shapes plus the older-block propagation,
broken boundaries, gate wake/sleep and all three chat-store outcomes on every
run.

## 11. Dashboard template and page-refresh gate

The live host with the report page written from the generated HTML:

```text
$ python3 scripts/dashboard.py all
{
  "title": "Host verify · son koşu",
  "page": "<!doctype html>...",
  "fingerprint": "32750c490802f8b8"
}

$ python3 scripts/dashboard.py page | tail -4
</div>
<!-- host-manager-dashboard v2 result=32750c490802f8b8 -->
</body>
</html>
```

The HTML page is a self-contained light document with a three-stat grid, an
intro note, badges for the last run, the drift table or clean state, the
clean-check pills and the recent-runs table; `html_preview` confirmed the
desktop and mobile renders with no console errors.

Two consecutive clean `hm verify` runs kept the same fingerprint
`32750c490802f8b8` while their volatile details changed:

```text
2026-12-16T05:36:25Z exit 0  12725 messages, 49 prior records  -> result 32750c490802f8b8
2026-12-16T05:36:26Z exit 0  12725 messages, 50 prior records  -> result 32750c490802f8b8
```

The report page carries the exact title from `state/declared.json`; dashboard
cards are not declared or checked by this skill. `hm verify` reports the
separate content line:

```text
  dashboard.content        page result 32750c490802f8b8 is current
exit 0
```

The page-refresh gate compares the page marker with the last verify result and
stays asleep while they match; a changed result, a stale marker or a broken
template wakes the routine instead. After both clean runs it still reports
current:

```text
$ python3 scripts/dashboard_gate.py --status
fingerprint: 32750c490802f8b8
page:         32750c490802f8b8
updated:      2026-12-16T04:58:36.726Z
verdict:      current

$ python3 scripts/dashboard_gate.py
dashboard gate: page result 32750c490802f8b8 current, updated 2026-12-16T04:58:36.726Z
{"wakeAgent": false}
```

`scripts/selftest.py` exercises the page path on a throwaway OpenBot store:
empty history output, Istanbul and UTC page times, all-in-one output, v2 HTML
template and stale-marker cases, missing and renamed page titles, verify
working without a dashboard card store, volatile-detail fingerprint stability,
status and fix sensitivity, and the gate's sleep/wake and stored fingerprint.
The `host-manager-dashboard-refresh` routine is installed with its
workspace launcher `host-manager-dashboard-gate.sh`; the standalone verify
routine spec is retired, so `routine_spec.py --selftest` reads the two remaining
specs (`directives-sync` and `dashboard-refresh`).

## 12. Docker template render and drift check

A throwaway clone of the hosts repository with two docker hosts and one native
host, isolated config and home. `<host>` is registered through `hm register`,
then `docker check` names what is missing without writing. Paths are trimmed to
`<tmp>` and host names are placeholders.

```text
$ bin/hm docker check
host-manager docker check
  repo       <tmp>/hosts-repo
  template   templates/docker

OK
  hosts/win-box: native host, no docker folder

DRIFT
  hosts/<host>: missing docker folder (2 files expected); run bin/hm docker render --host <host>
  hosts/<second-host>: missing docker folder (2 files expected); run bin/hm docker render --host <second-host>

2 drift line(s); render each docker host to close it

exit 3

$ bin/hm docker render --host <host> --dry-run
host-manager docker render (dry run)
  repo       <tmp>/hosts-repo
  template   templates/docker
  host       <host>
  runtime    docker
  folder     hosts/<host>/docker

  write      hosts/<host>/docker/Dockerfile
  write      hosts/<host>/docker/docker-compose.yml

would touch 2 file(s), nothing written

exit 0

$ bin/hm docker render --host <host>
...
  write      hosts/<host>/docker/Dockerfile
  write      hosts/<host>/docker/docker-compose.yml

  committed  hosts: render docker for <host>
  pushed     no, the commit stays local; --push sends it

exit 0

$ bin/hm docker render --host <host>
...
already rendered, no change

exit 0

$ head -3 hosts/<host>/docker/docker-compose.yml
# Generated by `hm docker render --host <host>` from templates/docker/docker-compose.yml.
# Do not edit by hand: change the template and render again.

$ git -C hosts-repo log --oneline -2
971cce6 hosts: render docker for <host>
64e1799 fixture <host>

$ bin/hm docker render --host win-box
host-manager docker render
  hosts/win-box/host.json declares runtime native; a native host carries no docker folder

exit 1

$ bin/hm docker check --host <host>
...
OK
  hosts/<host>: matches fresh render (2 files)

DRIFT
  none

exit 0
```

On this machine, against the real `<hosts-repo>` clone, `docker check`
names `hosts/<second-host>: missing docker folder (2 files expected)` and exits 3;
its `render --dry-run` plans only the two files and exits 0. Nothing in the real
clone was written.
