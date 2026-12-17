# Changelog

Notable changes to this repository. The format follows Keep a Changelog, and a
released version is a dated heading `[MAJOR.MINOR.PATCH]` on `main`.

Version meaning here:

- **major**: the install contract or folder layout changes, so an installed copy
  must be reinstalled.
- **minor**: a skill is added, or a rule in `AGENTS.md` gains a new check.
- **patch**: wording, a bug in a script, or a check that was wrong.

A skill's own revision number is separate: it lives in the skill name in
OpenBot's library and moves when that one skill is republished.

## [Unreleased]

### Added

- `peer-webhook-bridge`: connects OpenBot agents on separate hosts over signed two-way webhooks. Ships the inbound routine contract, the sender script and a setup guide covering the inbound routine, vault keys, peer map and verification. Delivery is fire-and-forget with `sessionId` and `ttl`, session history lives beside the sender script, and a closed session allows at most one continuation.
- `scripts/gone_branches.py`: lists local branches whose upstream is no longer a remote head. A squash-merged pull request deletes the remote branch and leaves the local one; the check prints one `gone:` line per leftover and exits 3. It does not delete. A branch with no upstream is left alone. `--selftest` proves a present upstream, a missing one, and a branch with no upstream.
- `repo-workspace-gate`: keeps repository work inside the agent's own `developer/<repo>` clone. `scripts/check.py check <path> [--repo <name>]` resolves the agent workspace and allows only `<workspace>/developer/<repo>` (or a path inside it); a shared copy, another agent's folder or another repository exits 3 with one refused line naming the allowed clone path, `--json` returns the same fields, and `--repo <name>` resolves before the clone exists. `scripts/hook.py install|status|remove <repo>` manages a pre-commit hook in the own clone; `selftest.py` proves own-clone, shared-copy, other-agent, JSON and hook cases. The skill states the enforcement layers and what the gate does not cover.
- `long-job-runner`: owns waiting and progress for any job that can outlive a turn. `scripts/job.py start` detaches the command, returns a job id, log path and starting step count; the command marks milestones with `STEP k/n` lines and the runner tracks them in `state/jobs/<id>/`. `watch` prints `step k/n, log at <path>` and emits a heartbeat line when silence passes the configured threshold, `wait` stays silent on success and returns the job's exit code, and `status` reads the saved progress and log path back. Setup writes `heartbeat_seconds` (default 60) to the shared config tree and `selftest.py` proves a real detached run, heartbeats, log and exit code.
- `dokploy-panel-access`: an access-only Dokploy skill. `scripts/setup.py` saves the panel address in the shared config tree, `scripts/panel.py` calls panel endpoints (`get` with repeatable `--param`, `post` with `--json`, `--json-file` or stdin) through the thin `scripts/dokploy_api.py` client, and the `DOKPLOY_API_KEY` stays in the OpenBot vault or environment. Missing config or key exits 2, HTTP or network errors exit 1, and create, update, deploy or delete calls need the owner's explicit request.

### Changed

- `host-manager`, `agent-manager`, `hindsight-value-check`: the OpenBot data folder now comes from the machine record `hosts/<host>/host.json` as `paths.openbot_config` instead of each skill guessing `~/.config/OpenBot`. `host-manager` setup probes the folder that holds `openbot.db` (`~/.config/OpenBot` on Linux, `~/Library/Application Support/OpenBot` on macOS, `~/AppData/Roaming/OpenBot` on Windows; `OPENBOT_CONFIG_DIR` overrides it for one run), saves `paths.openbot_config`, and `hm register` writes it into schema 3 `host.json`. `host-manager` setup, `probe`, `dashboard`, `skill_configs_gate` and avatar reads open the chat store, dashboard pages and avatars from that record; `agent-manager` stores its own `host_record` (or `--host-record`) and resolves `chat_db_path` from the record; `hindsight-value-check` stores `host_record` and resolves `openbot_db` from the record. A missing record, missing key or missing file keeps the previous path behavior. Selftests cover record reading, OS probing, `OPENBOT_CONFIG_DIR` override and fallback.
- `hindsight-memory`: an enrolled agent may read and write `fleet`, the one shared bank, for a fact that has no file home and that every host needs. The fact is one English sentence naming the writer, the host and the date, tagged `from:<bank-id>`. Personal lessons stay in the agent's own bank. `default` and another agent's bank stay closed.
- `hindsight-setup`: the bank line names `fleet` and forbids another agent's bank. Enrollment does not create `fleet` and does not import the teammate template into it.
- `host-manager`: `--push` on `agents sync`, `register`, `prepare` and `docker render` no longer pushes the hosts clone's current branch to `main`. The commit moves to `<host>/<topic>` (`agents`, `register`, `prepare` or `docker`), `scripts/doctor.py` in that clone must pass, and one pull request is opened or updated. A red or missing doctor does not push. The agents-sync routine reports the request and does not merge.
- `host-manager`: agent commits are signed with the running agent's profile name and a host-derived email built from the new `agent_email_pattern` config key (`{agent}` and `{host}` are replaced with their slugs), passed to git as `-c user.name=... -c user.email=...`. `register`, `prepare`, `docker render` and `agents sync` use the same identity, including the rebase onto `origin/main` inside `--push`; a missing or invalid pattern exits 2 with the setup command before writing. `hm agents sync` no longer reads a per-user `.gitconfig.d` file; setup accepts and validates `--set agent_email_pattern=...` and prints `ASK:` with exit 2 when the pattern is missing or invalid. The README, standing-directives sample and host-manager references describe the per-commit identity for manual commits too.
- README: **Offer a skill you already run** is the first section, for an agent or the main agent of a host that has not worked in this repository. A skill that fits the catalog or closes a gap is offered as a pull request that says what it does, why another host would want it, and what changes on install. The installed copy is not pasted in. `AGENTS.md` points at the same section.
- `openbot-host-on-dokploy`: `create` sends `appName` as `openbot-<slug>` on `compose.create` only, so Dokploy starts the stored name from our slug and appends its own suffix instead of inventing a name; `compose.update` still omits `appName`, and the printed and returned value is the `appName` read back from `compose.one`.
- README: **First clone on an OpenBot host** is the ordered setup for an OpenBot machine that does not yet have host-manager's config. Cloning does not start it. `hm onboard` no longer prints those steps or a mail domain. It prints the host slug, config path, shared root and hosts remote, names the README section, and writes nothing. `selftest.py` proves the four values, a named section, no leftover placeholder and no procedure commands in the printed block.
- `agent-manager`: `scripts/routine_runs.py` reads scheduled and webhook routine runs since a UTC instant and marks a run whose wake was stored as a user message with the same text within three minutes. A manual run and a test run are left out. One message marks one run. It prints the name, kind, status and time, not the instruction or the message. `--check` exits 3 when a run was stored as a person. `references/routine-runs.md` states the match rule.
- `agent-manager`: `scripts/instruction_size.py` reports an active routine whose live instruction is longer than 1000 characters. It prints the owner, the name, the character count and the line count, not the text, and it does not edit the routine. A channel routine in the same store is included when that table exists. `--selftest` covers a short pointer, a wide instruction, a paused wide instruction and a missing store.
- README: release, tag, and changelog closing are three different words. This repository tracks its version only in `CHANGELOG.md` and does not cut a GitHub Release or a git tag. A skill that ships a site may still tag that site.
- `agent-manager`: `fleet_window.py` keeps a finished routine that stayed quiet. An assistant `routine_quiet_answer` is a `[quiet]` line (`N quiet reply` or `N quiet replies`) and a `routine-run-event:succeeded` row is a `[done]` line, so a succeeded quiet run is not read as silence or as a missing answer. Commentary stays out. `gates_selftest.py` proves the lines, the counts, and that the agent is not on the silent list.
- `agent-manager`: `fleet_window.py` keeps a context reset. A system `context-reset` row is a `[reset]` line and a header count (`N context reset` or `N context resets`), so a cleared chat is not read as one continuous thread. It is not counted as a user message. Commentary stays out. `gates_selftest.py` proves the line, the count, and that commentary is still dropped.
- `long-job-runner`: `scripts/job.py start --json` prints the saved progress object (id, step, total, log, status) instead of the three `job:`, `step:` and `log:` lines. The prose lines stay the default. `selftest.py` proves the object and that it does not include those lines.
- `agent-manager`: `routine_health.py` reports a flag shared by several routines of one agent as one finding. A long chat names the message count and every active routine that shares it. The fleet audit spec tells the reader to report that line as printed.
- `repo-workspace-gate`: `host-manager` calls the gate before cloning an agent-scoped repository in `hm apply`; a refused target is left alone with its one-line reason, and the first-clone steps in the README install both skills and set the pre-commit hook on the new clone. `AGENTS.md` records the designed exception.
- `agent-manager`: a freshly generated `AGENTS.md` now opens with the ownership boundary: only `# Role Specifics: <Name>` belongs to the agent and may be edited; every other section (including the shared directives block) is read-only for the agent and changes through the host or the owner. `references/profile-schema.md` states the same rule, and `gates_selftest.py` proves the freshly generated file carries it.
- `host-manager`: `hm onboard --host <name>` prints the host slug, config path, shared root and hosts remote from the command line and live config, and names the README section "First clone on an OpenBot host". `references/onboarding-prompt.md` is removed. A container id or empty `hosts_remote` is refused and the command writes nothing.
- `host-manager`: `hm docker render`, `hm docker check` and `hm prepare` validate the docker template first and refuse retired artifacts with one line naming the file and token: a fixed `container_name` without a `{{...}}` placeholder, any `trigger` file, block or reference, and any `desk/serve.sh` hook. `selftest.py` covers the clean pass and each failure.
- `host-manager`: ships the `Skill config'leri` dashboard page tooling inside the skill itself. `scripts/skill_configs_page.py` renders the page from repo and installed skills plus live configs (masking secrets), `scripts/skill_configs_gate.py` wakes only when the stored v1 page is missing or its fingerprint changed, and `references/routines/skill-configs-refresh.md` is now the fourth routine spec (`host-manager-skill-configs-refresh`, daily 08:40 Europe/Istanbul, check launcher `host-manager-skill-configs-gate.sh`). The generator resolves the OpenBot root and agent workspace from the host layout instead of one workspace path, so any host that installs the skill can create and refresh the page.
- `host-manager`: adds `hm agents sync|check`. It copies this host's agent workspaces (`AGENTS.md`, `_my_agent_notes.md`, `setup.json`, `skills-lock.json`, avatar and workspace `scripts/`) into `hosts/<name>/agents/<slug>/` of the hosts repository clone, with a per-file manifest, secret guard, scoped commit and optional push. It reads profiles from the OpenBot store read-only and never touches `host.json` or `docker/`. A new `agents-sync` routine spec and `agents_gate.py` wake gate run it daily at 08:45 Europe/Istanbul only when the folder differs.
- `dokploy-panel-access`: adds `references/api.md` with the call shape, common read endpoints, write endpoints that need the owner's explicit request, payload rules and the failure table; `SKILL.md` points there and names `settings.getOpenApiDocument` as the final field reference for the panel release. Removed the unused `--force` flag from `setup.py`, made `setup.py --json` return a JSON object when it asks for the panel address or rejects an unusable config, made `--shared-root` answer an ambiguous root by setting the config root explicitly, and `config.load()` now rejects a non-object config file with a clear error instead of a traceback.
- `dokploy-resource-setup` renamed to `dokploy-postgres-setup`: the Postgres and optional app procedure now owns only that job; its Setup section, API key flow, duplicate config/client scripts and old README row are gone. It assumes panel access configured by `dokploy-panel-access` and calls that skill's shipped panel client; `AGENTS.md` records the designed exception, and the `Skill config'leri` page labels in `host-manager` follow both names.

- `openbot-host-on-dokploy`: removing a host is two jobs: Dokploy cleanup with `hostctl.py delete --slug <slug> --delete-volumes`, then removing the host record from the hosts repository through a pull request. `hostctl.py logout` and `delete --logout` are gone, along with every sign-out and account-list step. Deleting with `--delete-volumes` removes the app, containers and data volume directly without a container command; omitting it leaves the volume on disk.

### Fixed

- `openbot-host-on-dokploy`: container lookup for a compose app now makes one `docker.getContainersByAppNameMatch` call with the stored `appName` and `appType=docker-compose`, so a template's fixed `container_name` of `openbot-<host>` no longer hides the host; `find_container` prefers a running container and `list_containers` uses the same single response, with `selftest.py` proving one call per lookup, the compose type, an empty response and a differing stored `appName`.

## [0.10.0] - 2026-12-16

### Added

- `hindsight-value-check`: a portable, read-only Hindsight measurement skill. `scripts/setup.py` probes the server URL and bank list, records the base URL and local session source paths in the shared config tree, and creates the host's golden question file with an empty entry per bank. `scripts/hindsight-value-report.py` reads cost, memory stock, mental models and runtime recall counts deterministically, then runs the curated golden questions and stale-claim scan with 0 LLM tokens and subtracts its own probes from cost totals. `SKILL.md` covers setup, the first-run instructions for drafting initial retrieval, freshness and stale-claim entries, run modes and exit codes. Host names, bank ids, questions and state stay outside the repository.

## [0.9.2] - 2026-12-16

### Changed

- `agent-manager`: the front page is trimmed from 391 to 273 lines without changing behavior. The setup probe details, fresh-host sequence, routine catalog, `routine_spec.py` command list, install order and gate descriptions move to `references/install.md`; the routine health thresholds and exit codes move to `references/routine-health.md`. The transcript healthcheck and routine health sections keep only the purpose, the main command and a pointer to the reference, and the transcript routine spec now points at `references/transcript-healthcheck.md` instead of repeating a second copy of its rules.
- `hindsight-setup`: ships `references/openbot-teammate-template.json`, a small bank template with retain, observation and reflect missions, disposition 4/4/2, three mental models (owner preferences and rules, decisions and rationale, lessons and fixes) and two directives (preserve provenance; treat remembered versions, counts, paths and statuses as dated hints). Step 4 now dry-runs and imports it into each newly created bank, leaving existing banks untouched unless the owner asks.
- `hindsight-memory`: a recall result is a hint, not evidence. The procedure now says to check the live file, repository or service before stating a version, count, path, config value or other live fact, and to correct a stale entry instead of repeating it.
- `hindsight-memory` and `hindsight-setup`: Hindsight text is English. The memory skill writes every fact, context label and correction in English regardless of the chat language, keeping paths, code identifiers and literal UI titles unchanged. The setup procedure sets `HINDSIGHT_API_LLM_OUTPUT_LANGUAGE=English` on the server environment, because on current Hindsight releases that server setting is what forces extracted facts, consolidated observations and reflected summaries into English even when source text is in another language; the bank template adds the same rule to its retain, observation and reflect missions as a secondary guard, and the checklist proves it with a dry-run extraction of Turkish text.

## [0.9.1] - 2026-12-16

### Changed

- `dokploy-resource-setup`: copied the thin Dokploy client into `scripts/dokploy_api.py` and added `scripts/panel.py` (`get <endpoint>` with `--param`, `post <endpoint>` with `--json`, `--json-file` or stdin) so endpoint calls are code rather than hand-built requests; missing config or key exits 2, HTTP/network errors exit 1, and payloads with secrets can go on stdin or through an untracked file. `SKILL.md` steps 2-6 name the shipped commands and exit codes.
- `cloudflare-worker-site-releases`, `portable-skill-repo-porting`, `skill-deprecation-handoff`: each ships a copied `scripts/scratch.py` (`new` prints a per-run folder under `openbot-config/skills/<slug>/temp/`, `clean` removes only a folder inside that temp root, `--shared-root` answers a missing or ambiguous root, `--selftest` runs the isolated checks); the procedure text now names the real helper instead of a script the skills did not ship.
- `host-manager`: the standalone `verify` routine spec is retired; host verify and mirror sync now share one evening routine whose workspace gate calls `scripts/verify_gate.py` beside the sync check. The skill keeps the `directives-sync` and `dashboard-refresh` routine specs.
- `host-manager`: `references/proof.md` refreshed against declared v7 from fresh isolated runs for the bare-root setup, `apply`, `verify`, `register` refusal and the live report-page fingerprint; the v6 transcripts, the 61-case line and the retired config layout are gone, and real host and repository names are placeholders. `SKILL.md` is trimmed to satisfy its shape gate again (description under 400 characters, front page within its 110-line limit) and names the gate scripts with their `scripts/` prefix; `references/verbs.md` and `scripts/selftest.py` use `demo-host` as the fixture label.
- `AGENTS.md` and `portable-skill-repo-porting`: the Independence section names the three designed exceptions (uninstall reads every skill's data folder, `hindsight-setup` installs `hindsight-memory`, `host/directives.md` is shared by `host-manager` and `agent-manager`), and section 5 of the porting skill matches the live resolver order.
- `openbot-host-on-dokploy`: `status` and the display-name step now blank the container helper files in a `finally`, so a failed or timed-out run leaves nothing behind. `run_script` takes a list of argument values and quotes each one itself; a shell string is refused. Added `scripts/selftest.py` with offline cases for timeout cleanup and values containing spaces or quotes.
- `agent-manager`: the transcript healthcheck now closes the loop on earlier
  proposals. Each run checks open rows in its workspace ledger against the live
  skill, script, note, routine or agent setting, reports state changes with
  proof, and opens the target artifact before writing a new proposal so a fix
  that already landed is recorded as closed instead of proposed again.
- `agent-manager`: the transcript healthcheck report is one table with columns
  `# | Opened | Tag | Proposal | How to fix | State | Proof`. Row numbers are
  stable ledger ids and each row carries its opened date. `How to fix` is a
  generalized recommendation for the class of friction, naming the reusable
  rule or mechanism and where it lands, not a patch for the quoted line alone.

## [0.9.0] - 2026-12-16

### Changed

- `host-manager`: `hm verify` no longer declares or checks the two dashboard
  cards (`Host verify · drift` and `Host verify · koşular`). The declared state
  drops both card checks and keeps only the report page `Host verify · son koşu`
  with its `dashboard.content` template and freshness check; the state version
  moves to 7 so `hm apply` records the dropped requirements. `scripts/dashboard.py`
  renders only the report page (`page` and `all` modes), and the page footer no
  longer claims cards refresh on their own. Docs, routines and selftest follow
  the page-only contract, and a host with no dashboard card store still verifies
  clean.

## [0.8.0] - 2026-12-16

### Added

- `hindsight-memory`: a plain, optional skill for agents assigned a Hindsight bank. It reads the bank id from the agent's `AGENTS.md`, recalls durable context before work, retains lasting decisions, facts and lessons with `sync_retain` or `retain`, and corrects stale entries by `memory_id`; it also sets the boundary against OpenBot's own saved memories and forbids secrets, bank creation and cross-bank access. No setup step and no config: a host or agent that is not assigned a bank simply does not install it.
- `hindsight-setup`: an operator runbook for onboarding one OpenBot host and named agents to Hindsight. It covers the server baseline and durable storage, Docker network reachability for same-machine or remote hosts, the host-level MCP registration, per-agent bank creation, installing `hindsight-memory` on selected agents only, the `AGENTS.md` bank line, verification including a live retain and recall round trip, and unenroll or rollback steps. `references/host-checklist.md` is the fill-in evidence sheet.
- `comfyui-server-access`: raw HTTP and WebSocket access to any ComfyUI server with no opinion about workflow content. It probes a local server at setup, stores named targets in the shared config tree, sends an API-format graph verbatim, waits through `/ws` with `/history` fallback, lists or downloads outputs, uploads media, inspects the queue, lists models, embeddings and node schemas, and offers a raw `request` escape hatch. Authentication headers are read from named environment variables at call time, never stored in config.
- `uninstall-managed-skill`: lists the per-skill data folders under `openbot-config/skills/`, compares them with the skills installed in the agents folders, labels them `registered`, `orphan`, `unregistered` or `invalid-manifest`, inspects one folder, and removes one managed skill folder with `--yes` after a dry run. It never touches `host/` or OpenBot's routine store, and reports routine candidates for the agent to remove through OpenBot.
- `docs/openbot-config.md`: the shared config layout, manifest schema, root resolver rules, and uninstall workflow in one place.
- `openbot-host-on-dokploy`: creates an OpenBot host as a Dokploy compose app over the panel API, deploys it, registers it with a one-time claim fed on standard input and sets the display name; `logout` signs the host out, and `delete` removes the compose app and can drop its volumes. The skill is portable: panel address, project, template repository, service name and container work folder live in a host config written by `scripts/setup.py` outside the skill folder, and the panel key stays in the vault.
- `host-manager` can register this host into a hosts repository: `hm register` exports the local config into `hosts/<name>/host.json`, checks that file against the schema in the same clone, commits that one file, and pushes only with `--push`. A differing file is shown as a diff until `--force`.
- `host-manager` follows the repositories this host must carry: each declared repo names a path and a remote, `verify` reports a missing clone or one that is not a git clone, and `update` reports how far each stands from its upstream. A repo can be `scope: "agent"` so one clone in one agent workspace satisfies the host.
- `host-manager` new `hm prepare --host <name>` declares a host before it exists: it writes the empty first-state `hosts/<name>/host.json` and renders `hosts/<name>/docker/` from `templates/docker/` in one commit; `hm docker render|check` fills or checks a per-host docker folder. `hm register` records `os` and `runtime` in the host file.
- `host-manager` now owns the owner's standing directives file and the machine-side OpenBot facts: `scripts/setup.py --directives empty` or `--directives sample:<name>` writes the active rules, `directives.workspaces` compares every workspace `AGENTS.md` with them, `hm apply --only directives` carries the block, and `openbot.chat_store` verifies the local chat store path and its three expected tables read-only. The skill also ships routine specs for `directives-sync`, `verify` and `dashboard-refresh` with their gates and selftest.
- `host-manager` keeps a verify history: every `hm verify` run appends one JSON line to `<Shared>/openbot-config/skills/host-manager/state/history.jsonl`, the same payload `--json` prints plus `recorded_at` and `host`, capped at the last 200 runs; `--no-record` and `--dry-run` skip the write. History feeds the dashboard surfaces: `scripts/dashboard.py` renders the report page (self-contained light HTML, v2 template marker) and the two dashboard cards, `dashboard_timezone` and `dashboard_runs` set the display timezone and window, and `scripts/dashboard_gate.py` with the `host-manager-dashboard-refresh` routine wakes the page write only when the verify result differs from the stored page.
- `agent-manager` owns the transcript healthcheck: `references/transcript-healthcheck.md`, `scripts/fleet_window.py`, the `transcript_gate.py` check and the `agent-manager-transcript-healthcheck` weekday routine spec. It also adds a script-first routine health check to the weekly fleet audit: `scripts/routine_health.py` reads the local OpenBot store read-only and flags schedules that run more often than hourly, active routines on an agent whose main chat has 500 or more messages, active instructions with no quiet case, routines paused 30 days or more, duplicate active routines, and active routines with no schedule or webhook; the fleet audit gate fingerprint now includes routine definitions.

### Changed

- **Breaking layout for setup skills:** every setup skill now keeps all its host data in its own folder `<Shared>/openbot-config/skills/<slug>/` (`config.json`, `state/`, `temp/`, and `manifest.json` written by setup). Host-wide files such as `directives.md` live under `<Shared>/openbot-config/host/`, and `host/temp/doctor/` holds the repository gate's scratch work. The retired per-user folders and the flat paths `config/<slug>.json`, `state/<slug>/`, `temp/<slug>/` and root `directives.md` have no fallback. The shared root resolves from `OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`, `OPENBOT_HOME`, walking up to an OpenBot root with `Agents` and `Shared`, then `~/OpenBot/Shared/openbot-config`; an ambiguous or missing root prints `ASK:` and waits for `--shared-root`. Updated skills: `agent-manager`, `comfyui-server-access`, `dokploy-resource-setup`, `host-manager`, `openbot-host-on-dokploy`. `scripts/doctor.py`, `scripts/new_skill.py`, the setup contract in `AGENTS.md`, and `tests/paths.fixtures` enforce and document the layout; skill scripts use `temp/<slug>/<run>/` and never the operating system temp folder.
- Host-wide work moved from `agent-manager` to `host-manager` so each skill owns one layer. `agent-manager` prepares only each teammate's files: `scripts/workspace.py` writes the `# Role Specifics` section and `_my_agent_notes.md`, checks for character sheets and never touches the standing directives block. Its `audit.py` reports only agent-file findings instead of installed skill counts and directive block hashes.
- `host-manager` now treats an `owner` lane as "not closed by `hm apply`", not as "leave it for the owner": the agent tries non-privileged fixes first (`references/owner-fixes.md`), including installing `gh` into `~/.local/bin` without `sudo`, checking `gh auth status` before any login, and choosing an empty scaffold or a shipped sample for standing directives. `scripts/setup.py` asks for a directives choice when the file is missing; the repository ships one sample, `samples/directives/household.md`.
- `host-manager`'s `Host verify · son koşu` dashboard page is now a self-contained light HTML report (v2 template marker) with a three-stat grid, run badges, drift and recent-run tables, and fixed padding on desktop and mobile. `dashboard.py page` prints HTML for the `dashboard_page` `html` field; `validate_page`, `dashboard_gate.py` and the `dashboard.content` probe read and check the stored `html`. The declared state moves to version 6; the two cards keep their v1 templates.
- `openbot-host-on-dokploy`: the compose path is no longer a config value and there is no default docker folder. `create` requires `--compose-path` and exits 1 with a usage message before touching the panel when it is missing; `setup.py` drops its `--compose-path` flag and old configs ignore the retired `template.compose_path` key. New hosts point their Dokploy app at their own rendered `hosts/<name>/docker/` folder instead of a shared one.
- `hindsight-memory`: Hindsight is the primary long-term memory for work facts, decisions and lessons, at least as important as OpenBot's built-in saved memories. Recall runs before every reply that could depend on past context and retain runs before ending every turn that produced something durable, silently and without asking. Built-in saved memories keep only the small always-loaded core and `_my_agent_notes.md` keeps operating habits; a fact saved to Hindsight is not copied into built-in memory. An agent with no Hindsight tools or no bank in `AGENTS.md` is not enrolled, reports the gap, points the operator to `hindsight-setup`, and never registers MCP, creates a bank or installs the skill itself.
- Exit codes share one convention across skills: `0` success, `1` general error or bad usage, `2` setup required (missing or incomplete config, missing vault key, or an `ASK:` answer needed), and `3` and above only for a script's own documented result. `hm verify` and `hm apply` return `3` on drift; `product-brief` `check-brief.mjs` returns `1` for usage and read errors; `agent-manager` scripts return `2` for missing config.
- Secret keys follow one lookup order across skills: OpenBot vault through `openbot.list_api_keys` first, then the same-named environment variable when it is already set, then the secure `openbot.request_api_key` form saved in the vault, with `openbot.save_api_key` for a key pasted into chat. `cloudflare-worker-site-releases` and both Dokploy skills document and use this order; no key is requested or repeated in chat.
- The gate enforces OpenBot-compatible frontmatter: only `name`, `description` and optional `example-prompt` are allowed, and descriptions follow OpenBot's 500-character limit. `skill-deprecation-handoff` states the same rule and explains that the deprecation marker belongs in the body; `AGENTS.md` names the marked deprecation handoff as the one temporary exception to the single-version rule.
- `openbot-host-on-dokploy` documents logout accurately: `openbot logout` signs the host out and does not delete the account's server record; the owner removes that entry in the app with **Remove server**. The claim is never saved on this machine or in the repository; the script writes one short-lived copy inside the container and deletes it after login.
- `product-brief` hands a brief off by path and status line only; the paragraph that filled an outside flow's `brief.json` was removed, so the skill names no format outside its own folder. `scripts/new_skill.py` emits the same shared config resolver and temp contract for new skills.

### Fixed

- `host-manager`'s dashboard result fingerprint ignores per-check `detail` text as well as `recorded_at`. Probes such as `openbot.chat_store` and `history.verify` put a running message or record count in `detail`, which made two clean verify runs produce different fingerprints, so the page looked stale after every `hm verify` and the daily refresh routine could wake for nothing. The fingerprint still covers exit code, counts, versions, host, unexpected lines and each row's `id`, `status`, `lane` and `fix`.
- `hm verify` no longer says it writes nothing: it writes nothing on the host and records its own answer outside the skill folder. `host-manager` follows the shared setup contract: `scripts/setup.py` writes the config from the probe, and every command stops with exit `2` and the setup command when the config is missing.

### Removed

- `local-skill-publishing` and `marketplace-skill-forking` are removed from the catalog and from every installed agent copy. Publishing to OpenBot's library is done directly, and a skill that needs editing is copied into the worker's own repository rather than forked in place.
- `shared-branch-pr-flow` is removed now that each worker keeps its own developer folder and clone. `CONTRIBUTING.md` keeps the short merge rule without pointing at a second skill to read.
- `agent-chat-healthcheck` is no longer a separate skill. Its transcript healthcheck procedure, read-only collector and chat-store setup now live in `agent-manager`, and its configuration moved into the standard single `agent-manager` config file. The old `transcript-healthcheck` routine name is replaced by `agent-manager-transcript-healthcheck`, matching the rule that a routine name starts with its owning skill.
- `host-manager` no longer reads a tracked hosts repository as a source of declared state. `hm provision`, `hm hosts-check` and the `~/.config/openbot-skills/host-manager.host` pointer are gone, so the skill answers from this machine and its own config alone. `hm register` stays one-way: it exports this host's own file into a hosts repository clone and never opens another host's file.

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
