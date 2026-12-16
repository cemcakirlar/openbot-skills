# Changelog

Notable changes to this repository. The format follows Keep a Changelog, and a
released version is a git tag `vMAJOR.MINOR.PATCH` on `main`.

Version meaning here:

- **major**: the install contract or folder layout changes, so an installed copy
  must be reinstalled.
- **minor**: a skill is added, or a rule in `AGENTS.md` gains a new check.
- **patch**: wording, a bug in a script, or a check that was wrong.

A skill's own revision number is separate: it lives in the skill name in
OpenBot's library and moves when that one skill is republished.

## [Unreleased]

### Added

- `uninstall-managed-skill`: lists the per-skill data folders under `openbot-config/skills/`, compares them with the skills installed in the agents folders, labels them `registered`, `orphan`, `unregistered` or `invalid-manifest`, inspects one folder, and removes one managed skill folder with `--yes` after a dry run. It never touches `host/` or OpenBot's routine store, and reports routine candidates for the agent to remove through OpenBot.
- `docs/openbot-config.md`: the shared config layout, manifest schema, root resolver rules, and uninstall workflow in one place.

- `comfyui-server-access`: raw HTTP and WebSocket access to any ComfyUI server with no opinion about workflow content. It probes a local server at setup, stores named targets in the shared config tree, sends an API-format graph verbatim, waits through `/ws` with `/history` fallback, lists or downloads outputs, uploads media, inspects the queue, lists models, embeddings and node schemas, and offers a raw `request` escape hatch. Authentication headers are read from named environment variables at call time, never stored in config.
- `hindsight-memory`: a plain, optional skill for agents assigned a Hindsight bank. It reads the bank id from the agent's `AGENTS.md`, recalls durable context before work, retains lasting decisions, facts and lessons with `sync_retain` or `retain`, and corrects stale entries by `memory_id`; it also sets the boundary against OpenBot's own saved memories and forbids secrets, bank creation and cross-bank access. No setup step and no config: a host or agent that is not assigned a bank simply does not install it.
- `hindsight-setup`: an operator runbook for onboarding one OpenBot host and named agents to Hindsight. It covers the server baseline and durable storage, Docker network reachability for same-machine or remote hosts, the host-level MCP registration, per-agent bank creation, installing `hindsight-memory` on selected agents only, the `AGENTS.md` bank line, verification including a live retain and recall round trip, and unenroll or rollback steps. `references/host-checklist.md` is the fill-in evidence sheet.
- `agent-manager` now includes a script-first routine health check in the weekly
  fleet audit. `scripts/routine_health.py` reads the local OpenBot store
  read-only and flags schedules that run more often than hourly (over 24 runs a
  day), active routines on an agent whose main chat has 500 or more messages,
  active instructions with no quiet case, routines paused 30 days or more,
  duplicate active routines (same name or instruction), and active routines with
  no schedule or webhook. `references/routines/fleet-audit.md` adds these as a
  fifth reporting item without changing the live routine instruction. The fleet
  audit gate fingerprint now includes routine definitions (name, instruction,
  active state, schedule and webhook), so a routine edit wakes the next audit and
  an unchanged fleet stays asleep. Setup checks the three routine tables in the
  local store, and `scripts/gates_selftest.py` proves the new findings and gate
  wake path.

### Changed

- `hindsight-memory`: Hindsight is now the primary long-term memory for work
  facts, decisions and lessons, at least as important as OpenBot's built-in
  saved memories. Recall runs before every reply that could depend on past
  context and retain runs before ending every turn that produced something
  durable, silently and without asking. Built-in saved memories keep only the
  small always-loaded core and `_my_agent_notes.md` keeps operating habits; a
  fact saved to Hindsight is not copied into built-in memory.
- `openbot-host-on-dokploy`: the compose path is no longer a config value and
  there is no default docker folder. `create` requires `--compose-path` and
  exits 1 with a usage message before touching the panel when it is missing;
  `setup.py` drops its `--compose-path` flag and old configs ignore the retired
  `template.compose_path` key. New hosts point their Dokploy app at their own
  rendered `hosts/<name>/docker/` folder instead of a shared one.
- `host-manager`: new `hm prepare --host <name>` writes the empty first-state
  `hosts/<name>/host.json` and renders `hosts/<name>/docker/` from
  `templates/docker/` in one commit, so a Docker host can be declared and
  pointed at its own folder before it exists. `--dry-run`, `--push`, `--force`
  and explicit `--os`, `--runtime`, `--agents-root`, `--shared-root`,
  `--state-version` are supported; a second run is `already prepared, no
  change`. `scripts/selftest.py` covers the new verb.
- **Breaking layout for setup skills:** every setup skill now keeps all its host data in its own folder `<Shared>/openbot-config/skills/<slug>/` (`config.json`, `state/`, `temp/`, and `manifest.json` written by setup). Host-wide files such as `directives.md` live under `<Shared>/openbot-config/host/`, and `host/temp/doctor/` holds the repository gate's scratch work. The retired flat paths `config/<slug>.json`, `state/<slug>/`, `temp/<slug>/` and root `directives.md` have no fallback. Updated skills: `agent-manager`, `comfyui-server-access`, `dokploy-resource-setup`, `host-manager`, `openbot-host-on-dokploy`. `scripts/doctor.py`, `scripts/new_skill.py`, the setup contract in `AGENTS.md`, and `tests/paths.fixtures` enforce and document the new layout.
- `host-manager`: the `Host verify · son koşu` dashboard page is now a
  self-contained light HTML report (v2 template marker) with stat cards, run
  badges, drift and recent-run tables, and fixed padding on desktop and mobile.
  `dashboard.py page` prints HTML for the `dashboard_page` `html` field;
  `validate_page`, `dashboard_gate.py` and the `dashboard.content` probe read
  and check the stored `html`. Docs and the refresh routine follow the new page
  format; the two cards keep their existing v1 template.
- `hindsight-memory` now names the boundary in its failure path: an agent with no Hindsight tools or no bank in `AGENTS.md` is not enrolled, reports the gap, points the operator to `hindsight-setup`, and never registers MCP, creates a bank or installs the skill itself.
- `host-manager` now treats an `owner` lane as "not closed by `hm apply`", not
  as "leave it for the owner": the agent tries non-privileged fixes first
  (`references/owner-fixes.md`), including installing `gh` into `~/.local/bin`
  without `sudo`, checking `gh auth status` before any login, and choosing an
  empty scaffold or a shipped sample for standing directives. The `tool.gh`
  and `tool.pnpm` fix messages now match the host image and avoid the retired
  corepack path. `scripts/setup.py` asks for a directives choice when the file
  is missing, copying from `samples/directives/` with `--directives sample:<name>`
  or writing the skeleton with `--directives empty` (`--scaffold` remains an
  alias). The repository now ships one directive sample, `samples/directives/household.md`.

- **Breaking:** skill config, state and scratch work moved from per-user folders
  into the shared OpenBot config tree `<Shared>/openbot-config/` with
  `config/<slug>.json`, `state/<slug>/` and `temp/<slug>/<run>/`. The root
  resolves from `OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`, `OPENBOT_HOME`,
  walking up from the working directory and installed script to an OpenBot root
  with `Agents` and `Shared`, then `~/OpenBot/Shared/openbot-config` when it
  exists; an ambiguous or missing root prints `ASK:` and waits for
  `--shared-root <Shared path>`. `OPENBOT_SKILLS_CONFIG` and
  `OPENBOT_SKILLS_STATE` stay as explicit test/maintenance overrides only. Old
  per-user config and state paths are no longer read, migrated or written, so a
  host with only the old config is treated as not configured and runs setup
  again. Deleting `<Shared>/openbot-config/` removes every config, state, cache
  and scratch file the skills own. `directives_path` empty now means
  `<Shared>/openbot-config/directives.md`. Procedures that need scratch space
  (`cloudflare-worker-site-releases`, `skill-deprecation-handoff`,
  `portable-skill-repo-porting`) use `temp/<slug>/<run>/` and remove it in a
  `finally` step; skill scripts never use the operating system temp folder.
  `scripts/doctor.py` now rejects legacy per-user paths and temp calls, requires
  the shared resolver and `--shared-root`, and runs each setup against an
  isolated `OPENBOT_SKILLS_HOME` with a fake home to prove it writes only under
  the shared config root. `scripts/new_skill.py` emits the same resolver and
  temp contract for new skills. `host-manager` and `agent-manager` store state
  and gate fingerprints under `<Shared>/openbot-config/state/<slug>/`, and
  OpenBot's own store is located with `OPENBOT_CONFIG_DIR` or `~/.config/OpenBot`
  only.

- Host-wide work moved from `agent-manager` to `host-manager` so each skill owns
  one layer. `host-manager` now owns the owner's standing directives file:
  `scripts/setup.py --directives empty` (or its alias `--scaffold`) writes an
  empty skeleton, `scripts/directives.py` compares every workspace `AGENTS.md`
  with the active file, `hm verify` reports
  `directives.workspaces` (host lane for one identical older block or a fresh
  workspace with a clear role section; owner lane for a split fleet or a broken
  boundary), and `hm apply` carries the block, with `hm apply --only directives`
  closing that group alone. `references/directives-schema.md` and the
  `host-manager-directives-sync` routine moved with it; the old
  `agent-manager-directives-sync` routine name is retired.
- `host-manager` also owns the machine-side OpenBot facts: `openbot.chat_store`
  verifies the local chat store path and its three expected tables read-only,
  and setup probes the store location. The layout standard (agent prefix, both
  skill roots, OpenBot config folder) is written down in `references/state.md`.
  The declared state version goes to 5; existing configs need `hm apply` once so
  the accepted version catches up.
- `agent-manager` prepares only each teammate's files: `scripts/workspace.py`
  writes the `# Role Specifics` section and `_my_agent_notes.md`, checks for
  character sheets and never touches the standing directives block.
  `scripts/refresh_directives.py` and `scripts/directives_gate.py` were removed
  with the host layer. Its `audit.py` now reports only agent-file findings (role
  section, notes shape) instead of installed skill counts and directive block
  hashes, and the weekly fleet audit checks four things instead of five.
- `host-manager` now ships routine specs for both host routines (`directives-sync`
  and `verify`) with `scripts/routine_spec.py`, `scripts/directives_gate.py`,
  `scripts/verify_gate.py` and `scripts/selftest.py`; `config.example.json` grows
  `directives_path`, `header_note`, `role_heading`, `agent_prefix` and
  `chat_db_path`. The default directives file path is the shared
  `openbot-skills/directives.md` in the config root, outside any skill folder.
- The repository gate accepts a directives schema in whichever skill carries the
  directives scripts, instead of tying it to `apply_directives.py`.

### Removed

- `local-skill-publishing` and `marketplace-skill-forking` are removed from the
  catalog and from every installed agent copy. Publishing to OpenBot's library
  is done directly, and a skill that needs editing is copied into the worker's
  own repository rather than forked in place.
- `shared-branch-pr-flow` is removed now that each worker keeps its own
  developer folder and clone. `CONTRIBUTING.md` keeps the short merge rule
  without pointing at a second skill to read.
- `agent-chat-healthcheck` is no longer a separate skill. Its transcript
  healthcheck procedure, read-only collector and chat-store setup now live in
  `agent-manager`, and its configuration moved into the standard single
  `agent-manager` config file. The old `transcript-healthcheck` routine name is
  replaced by `agent-manager-transcript-healthcheck`, matching the rule that a
  routine name starts with its owning skill.
- `host-manager` no longer reads a tracked hosts repository as a source of
  declared state. `hm provision`, `hm hosts-check` and the
  `~/.config/openbot-skills/host-manager.host` pointer are gone, so the skill
  answers from this machine and its own config alone. `hm register` stays
  one-way: it exports this host's own file into a hosts repository clone and
  never opens another host's file.

### Added

- `host-manager` now templates and renders its dashboard surfaces from the
  verify history. `scripts/dashboard.py` produces the drift number card, the
  runs drift chart, the report page markdown, or all of them as one JSON view;
  `references/dashboard.md` documents the v1 templates, model-free card refresh
  plan and page publishing. Config gains `dashboard_timezone` (default
  `Europe/Istanbul`) and `dashboard_runs` (default 12). The declared state moves
  to version 6 with a separate `dashboard.content` check for card templates,
  refresh commands and page fingerprint freshness, and
  `scripts/dashboard_gate.py` with the `host-manager-dashboard-refresh` routine
  wakes the page write only when the verify result differs from the stored page.
- `agent-manager` now owns the transcript healthcheck: `references/transcript-healthcheck.md`,
  `scripts/fleet_window.py`, the `transcript_gate.py` check and the
  `agent-manager-transcript-healthcheck` weekday routine spec. Setup probes
  the local `openbot.db` and asks `--db <path>` only when no store works. New
  config keys: `chat_db_path`, `chat_agents_table`, `chat_threads_table`,
  `chat_messages_table`.
- `openbot-host-on-dokploy` now removes hosts too: `logout` signs the host out
  of the OpenBot account and verifies `Account: signed out`, while `delete`
  removes the compose app from Dokploy and can sign out first (`--logout`) and
  drop the compose volumes and data (`--delete-volumes`).
- `openbot-host-on-dokploy` creates an OpenBot host as a Dokploy compose app
  over the panel API, deploys it, registers it with a one-time claim fed on
  standard input and sets the display name. Revision 2 fixes `register` to
  judge only the `== after ==` block. The skill is portable: panel address,
  project, template repository, service name and container work folder live in
  a host config written by `scripts/setup.py` outside the skill folder, and the
  panel key stays in `DOKPLOY_API_KEY`. The one container mount it writes to is
  declared in `references/host-paths.md`.
- `host-manager` can register this host into a hosts repository: `hm register`
  exports the local config into `hosts/<name>/host.json`, checks that file
  against the schema in the same clone, commits that one file, and pushes only
  with `--push`. The direction is machine to repository: no other host file is
  read and nothing is scanned, a differing file is shown as a diff until
  `--force`, and a rejected push gets one rebase retry before it exits 1.
- `host-manager` follows the repositories this host must carry: each declared
  repo names a path and a remote, `verify` reports a missing clone or one that is
  not a git clone, and `update` reports how far each stands from its upstream.
  A repo can be `scope: "agent"` so one clone in one agent workspace satisfies the
  host, and `{me_folder}` fills the agent folder name from the location of the
  copy that runs, never from a caller-supplied value.
- `host-manager` keeps a history: every `hm verify` run appends one JSON line to
  `~/.local/state/openbot-skills/host-manager/history.jsonl`, the same payload
  `--json` prints plus `recorded_at` and `host`, capped at the last 200 runs.
  `--no-record` and `--dry-run` skip the write.
- The dashboard is part of the declared state: `dashboard` checks a card or a
  report page by its exact title in OpenBot's own store, and `history` checks how
  long ago the last verify run happened. The declared version goes to 3.
- `host-manager` declares the folders OpenBot creates for itself under the agents
  root, with a reason each. `openbot-workflow-builder` was reported as a stray
  workspace on this host though OpenBot made it for the workflow canvas
  assistant. A folder with no entry still shows up, so a real stray one is not
  hidden. The declared version goes to 4.

### Fixed

- `host-manager`'s dashboard result fingerprint ignores per-check `detail` text
  as well as `recorded_at`. Probes such as `openbot.chat_store` and
  `history.verify` put a running message or record count in `detail`, which made
  two clean verify runs produce different fingerprints, so the page looked
  stale after every `hm verify` and the daily refresh routine could wake for
  nothing. The fingerprint still covers exit code, counts, versions, host,
  unexpected lines and each row's `id`, `status`, `lane` and `fix`.

### Changed

- Secret keys follow one lookup order across skills: OpenBot vault through
  `openbot.list_api_keys` first, then the same-named environment variable when
  it is already set, then the secure `openbot.request_api_key` form saved in the
  vault, with `openbot.save_api_key` for a key pasted into chat.
  `cloudflare-worker-site-releases` and both Dokploy skills document and use
  this order; no key is requested or repeated in chat. Each skill keeps its own
  config file in the shared `openbot-skills/<slug>.json` standard. `AGENTS.md`
  and `README.md` state the flow as the repository rule.
- `host-manager` no longer names `agent-manager` or `repo-bootstrap` in its
  scope note; the boundary is described in plain words so the skill stays
  independent of other skills. `AGENTS.md` records the same independence rule.
- Exit codes share one convention across skills: `0` success, `1` general error
  or bad usage, `2` setup required (missing or incomplete config, missing vault
  key, or an `ASK:` answer needed), and `3` and above only for a script's own
  documented result. `fleet_window.py` now uses `1` for bad arguments and `2`
  for a missing or unconfigured chat store; missing config in `agent-manager`
  scripts returns `2`, and `hm register` without a config returns `2`.
- `openbot-host-on-dokploy` documents logout accurately: `openbot logout` signs
  the host out and does not delete the account's server record; the owner removes
  that entry in the app with **Remove server**.
- The gate enforces OpenBot-compatible frontmatter: only `name`, `description`
  and optional `example-prompt` are allowed, and descriptions follow OpenBot's
  500-character limit. `skill-deprecation-handoff` states the same rule and
  explains that the deprecation marker belongs in the body.
- `hm verify` no longer says it writes nothing. It writes nothing on the host and
  records its own answer outside the skill folder, so the promise a new revision
  would otherwise erase is now "the host is not touched".
- Exit codes are consistent across every skill: drift or findings found by a
  check return `3` (`agent-manager` `notes.py check` and
  `refresh_directives.py --check`, `host-manager` `verify` and `apply`), while
  bad usage or errors return `1`. `product-brief` `check-brief.mjs` returns `1`
  for usage and read errors; an `ASK:` answer in `agent-manager` scripts returns
  `2`; an unknown routine spec returns `1`. `manager-notes.md` lists the table
  row by row and matches `AGENTS.md` and `README.md`.
- `host-manager` follows the shared setup contract: `scripts/setup.py` writes
  the config from the probe, and every command stops with exit `2` and the setup
  command when the config is missing. `hm apply` no longer writes the config
  itself, and the first-run proof was rerun against the isolated home.
- `openbot-host-on-dokploy` says plainly that the claim is never saved on this
  machine or in the repository, while the script writes one short-lived copy
  inside the container and deletes it after login. The `invalid_name` failure
  row now matches the name padding and length rules in the code.
- `AGENTS.md` names the marked deprecation handoff as the one temporary
  exception to the single-version rule, matching `skill-deprecation-handoff`.
- `README.md` names `v0.7.1` as the current tag, matching the repository tags.
- `product-brief` hands a brief off by path and status line only; the paragraph
  that filled an outside flow's `brief.json` was removed, so the skill names no
  format outside its own folder.
- `scripts/new_skill.py` now generates the same config layout the gate enforces
  (`%APPDATA%`, `$XDG_CONFIG_HOME`, `~/.config` with `OPENBOT_SKILLS_CONFIG`),
  rejects descriptions over OpenBot's 500-character limit, and returns `1` for
  bad arguments just like the skills it scaffolds.
- `CHANGELOG.md` records the released `v0.7.1` tag under its own `[0.7.1]`
  heading and keeps only later work under `[Unreleased]`.

## [0.7.1] - 2026-12-14

### Changed

- `host-manager` no longer requires `rsync` or `sqlite3`. The declared state
  drops both, so the version goes to 2, and a host that carries 1 is one
  `hm apply` behind. Neither tool was used by the skill itself; a required line
  nobody acts on only woke the weekly routine with the same two sentences.
- `host-manager` says plainly what the exit code counts: a declared line that
  differs. A line under `UNEXPECTED` is reported and leaves the exit code alone,
  because the declared state names nothing it could hold wrong.

## [0.7.0] - 2026-12-14

The fleet gains a skill that owns the host itself, and the management skill
covers a teammate's whole life instead of one moment of it.

### Added

- `host-manager`: a bare machine is brought to a fleet-ready host and kept there
  with three commands, `hm update`, `hm verify` and `hm apply`, over one
  versioned declared state. It reads no other skill's folder or config.
- Four skills taken in from a working fleet and made host-agnostic:
  `product-brief` (one-page brief before anyone builds, with
  `scripts/check-brief.mjs` as the gate), `dokploy-resource-setup` (remote
  Postgres and app on a Dokploy panel, panel address through
  `scripts/setup.py`), `cloudflare-worker-site-releases` (version, changelog,
  tag and live verification in one order) and `skill-deprecation-handoff` (a
  replacement marked in three places, removal tied to the successor's first real
  run).
- `dokploy-resource-setup` stores only the panel address and reads
  `DOKPLOY_API_KEY` from the environment on each call, so the key never reaches
  a config file, a log or a message.
- `agent-manager` ships three routines instead of one, each with its own gate:
  `notes-promotion`, `fleet-audit` and `directives-sync`. A spec now carries its
  own `pointer:` block and the gate script it launches, so the live instruction can
  differ per routine without any code change and one workspace can hold one
  launcher per routine.
- `scripts/fleet_audit_gate.py` wakes the audit on a changed file, a changed skill
  list, or a pass older than 14 days, because a profile, a model or a routine
  changes in the app and leaves every file untouched.
- `scripts/directives_gate.py` compares the owner's file with every workspace block
  and prints one verdict: `in-sync`, `all-follow-older`, `split`, `missing-block`.
  `--status` says the same in words, so the directives routine repairs only pure
  propagation and reports a split instead of guessing.
- `scripts/routine_spec.py --plan` is the whole routine install in one read, and
  `--check-all` is the whole check in one read: every spec against one saved
  `list_routines` answer, both directions, so a missing routine and a live
  `agent-manager-*` routine that no spec describes both fail with exit 3.
- `setup.py` reads the install back: workspace, note and block counts, directives
  size and section count, and how many routine specs are waiting. It prints the
  ordered next steps, so a fresh host is finished by an agent with at most one
  question to the owner.
- `config.state_path()` keeps a gate's fingerprint next to the config file, so a
  host that points `OPENBOT_SKILLS_CONFIG` at a second fleet no longer has one
  state file overwriting the other.
- `agent-manager` ships the routine it owns instead of leaving it to memory:
  `references/routines/notes-promotion.md` holds the definition, and
  `scripts/routine_spec.py` renders the exact `create_routine` arguments, installs
  the check script into a workspace, and compares a live routine with the spec
  field by field. The live instruction is a short pointer to the spec file, so
  editing the wording never means editing six installed routines. `--verify` reads
  both the saved create result and a `list_routines` result, and `--selftest`
  proves that on four cases with no live routine at hand. Routine names
  now carry the skill that owns them, as in `agent-manager-notes-promotion`, so the
  next install finds the routine instead of creating a second one.
- `scripts/notes_gate.py` is the check script a notes routine runs first. It
  fingerprints every `_my_agent_notes.md`, every `AGENTS.md` and the directives
  file, and prints `{"wakeAgent": false}` when none of them changed, so a
  standing notes pass costs nothing until a file moves.
- `agent-manager` runs a teammate's whole life instead of one moment: create
  from a brief, audit the fleet in one table, change a profile, skill or routine,
  promote a habit out of a note, and retire an agent with its work moved first.
  The create flow and the host-directives contract are carried over from
  `agent-designer`, which this release removes.

### Removed

- `agent-chat-healthcheck` drops the `LICENSE.txt` and `NOTICE.txt` it
  inherited from the skill it was built on. The skill has since been rewritten
  to the point that no sentence of its behaviour is the original, so carrying a
  PolyForm licence and a third-party notice next to this repository's MIT
  licence states two different owners for one folder. The folder is now covered
  by the repository licence like every other skill, and the repository ships no
  `NOTICE` files as a convention.
- `agent-designer` is gone from the repository, not only marked deprecated.
  `agent-manager` has covered its job since the previous release, and a retired
  skill left in the catalog is still a second name for one procedure. A host
  that still holds an installed copy uninstalls it from the library first.

### Deprecated

- Nothing at present. `agent-designer` was the last entry and it is removed in
  this release.

### Changed

- `shared-branch-pr-flow` regains what the port dropped: protecting the base with
  a repository ruleset, the note that squash authors the new commit with the
  merging account, the rebase rule, and one clone per worker. The local source
  had grown those sections after the portable copy was made, so the newer text
  now lives in one place.
- Six skills were carrying two bodies: the portable copy here and an older local
  revision. `agent-chat-healthcheck`, `local-skill-publishing`,
  `marketplace-skill-forking`, `portable-skill-repo-porting`,
  `publish-identity-gate` and `shared-branch-pr-flow` now match the folder here
  exactly.

### Fixed

- `fleet_window.py` listed only agents that wrote in the window, so a silent
  agent vanished from the audit instead of showing up as a finding: no block, no
  name, exit 0. Every known agent now gets a bucket, quiet ones end the text as
  `silent (n with no messages in window): ...`, JSON marks them `"silent": true`,
  and a single quiet agent comes back with exit 3 instead of an empty report.
- `fleet_window.py` no longer lets a bad input look like silence: `--since` and
  `--until` are parsed as ISO times, a reversed window is an argparse error, and
  `--chars` below 1 is clamped where it used to lengthen the text and invent a
  message.
- A message whose thread row is missing is reported as unattributable in a
  warning line instead of disappearing into the silent list. Agents that share a
  name, an unknown `--agent` id, a numeric name and a name with a line break each
  give one honest line. A missing store exits 2 as `SKILL.md` always said, not 1
  with a traceback.

## [0.6.2] - 2026-12-12

### Added

- Fourteen fixture cases from a second corpus: ten red lines measured on this
  gate, one per shape, and two pairs that separate a route from a container path.
  The corpus reports 35 findings across 18 skills in total; ten covers every
  shape once, which is what a fixture file is for.

### Fixed

- `app` and `workspace` are container roots and also the first word of a web
  route. An HTTP method in front of the token decides which one it is, so
  `GET /app/dashboard` passes while `WORKDIR /app/dashboard` fails.

## [0.6.1] - 2026-12-12

### Fixed

- The absolute-path pattern skipped a path beside a quote, a backtick, a bracket
  or a brace, which is exactly how skill text writes one. Four backticked paths
  on a second host went unseen while their bare-prose twin was caught. The
  lookbehind now skips only what makes a token relative: a word character, a
  dot, a slash, a backslash or an environment sigil.
- Widening the net needs three filters, or the gate flags routes and regular
  expressions as host paths. A token after `.` is relative, a token carrying a
  regex metacharacter is a pattern, and a first segment outside the top-level
  roots is a route, a slash command or a placeholder. The root list is closed,
  so it is not a blocklist of machines. A UNC token with a doubled backslash
  inside it is JSON escaping, not a share.
- Twelve fixture cases from a real skill corpus, four must-fail and eight
  must-pass, so the shape that hid the paths stays covered.

## [0.6.0] - 2026-12-12

The portability gate now measures portability instead of remembering machines.

### Added

- `tests/paths.fixtures` and `tests/commands.fixtures`, with the runner inside
  `doctor.py`: every case states whether it must pass or fail, so a rule that
  stops matching the machine in front of it goes red here first. The failing
  cases come from a second host's skills, with agent ids and folder names
  replaced by placeholders.
- A command check: `TZ=`, `chmod`, `bash x.sh`, `export NAME=`, `setsid`,
  `nohup` and `/tmp` in skill text fail, unless the same line names the
  platform or says the step is optional. The OS assumption usually lives in the
  prose, where nothing used to look at it.
- `references/host-paths.md`: one `allow <prefix>  key <CONFIG_KEY>  why ...`
  line per host mount. The gate reads the key from `config.example.json` and
  fails the allowance when it is missing, so an exception cannot become a new
  blocklist.
- `config.py` in both skills resolves `%APPDATA%` on Windows, then
  `$XDG_CONFIG_HOME`, then `~/.config`. The gate requires that order.

### Changed

- The path check is an allowlist. A path passes when it is relative, starts with
  `~`, or arrives through an environment variable or a declared config key;
  everything else fails with the fix named in the message. Absolute paths that
  cover one operating system at a time (`/opt`, `/srv`, `/mnt`, `/Volumes`,
  `/private`, UNC shares) now fail, and a `/tmp` example fails too.
- `agent-chat-healthcheck`: routine setup is now deterministic. The skill calls
  `list_routines` first, updates the routine that already runs it whatever its
  name, and creates `transcript-healthcheck` only when none does. The instruction
  comes from `references/routine.md`, with no placeholder left in it, so a second
  host cannot end up with two routines reading the same chats.
- `.gitignore` now covers harness state that appears inside a checkout
  (`context-mode/`, `.codex/`, `.cursor/`, `.opencode/`), Python caches and
  virtualenvs, editor and OS clutter, and a scratch folder. No tracked file is
  matched by the new patterns.
- A skill that failed no longer prints `ok` after its failures.

### Fixed

- The Windows drive pattern needed two backslashes, so a path written the way a
  Windows host writes it passed the gate untouched.
- `portable-skill-repo-porting` cloned into `/tmp` in its own example, which the
  published gate approved and a Windows reader cannot follow.

## [0.5.0] - 2026-12-12

### Added

- `scripts/new_skill.py`: scaffolds `skills/<slug>/`, with or without a setup
  step, and inserts the catalog row in alphabetical order. Deterministic, never
  overwrites an existing folder.
- `.github/pull_request_template.md`: the review checklist, including a field
  for real run evidence.
- `CHANGELOG.md`, and this repository's first release tags.
- The gate now compiles every script, and fails on a syntax error.
- The gate checks the setup contract in code, not only in prose: an
  `OPENBOT_SKILLS_CONFIG` override, an `ASK:` line for a value that cannot be
  probed, and exit codes documented in the docstring.
- The gate runs `scripts/setup.py` with a temporary config and fails if the
  skill folder changed. This is what keeps an installed copy from being erased
  by the next update. `--fast` skips that run for a quick edit loop.

### Changed

- `agent-chat-healthcheck`: the setup docstring now states all three exit codes.

## [0.4.0] - 2026-12-11

### Added

- `portable-skill-repo-porting`: how this repository was built, with the trap
  that breaks each step.

## [0.3.0] - 2026-12-11

### Added

- `agent-designer`, with the rules block as schema in the repository and
  sentences on the host.

## [0.2.0] - 2026-12-11

### Added

- `local-skill-publishing`, `marketplace-skill-forking`.

## [0.1.0] - 2026-12-11

### Added

- Initial set: `agent-chat-healthcheck`, `publish-identity-gate`,
  `shared-branch-pr-flow`.
- `scripts/doctor.py` portability gate, run on every push and pull request.
- The setup contract: probe first, ask at most three questions, store the config
  outside the skill folder.
