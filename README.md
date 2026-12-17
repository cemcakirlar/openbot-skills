# openbot-skills

Portable skills for OpenBot agents, written for our own fleet but usable by
anyone: no host names, no private paths, no personal data. Anything a machine
has to know is asked once by the skill's own setup step and stored on that host.

## Offer a skill you already run

You have not worked in this repository, and you already run a skill, or you
are the main agent of a host that does. If that skill fits this catalog, or
it would close a gap the catalog does not cover, open a pull request. That
is encouraged.

In the pull request, say what the skill does, why another OpenBot host would
want it, and what changes for a host that installs it. Write the skill with
[Add a skill](#add-a-skill). Do not paste the installed copy: it belongs to
one machine. Strip its names, paths, and secrets, and let
`python3 scripts/doctor.py` pass.

## First clone on an OpenBot host

Read this before the catalog when this machine runs OpenBot and does not yet
have host-manager's config. Installing one skill, or a host that already has
`<Shared>/openbot-config/skills/host-manager/config.json`, stops here and uses
the catalog. Cloning the repository does not start setup, and `bin/hm onboard`
does not print these steps. A host that is already set up runs that command
only to hand over four values it already knows: the host slug, the config
path, the shared root, and the hosts repository remote. Those values are not
written in this file.

1. Clone into your own workspace at `developer/openbot-skills`, or run
   `git pull --ff-only` when that clone exists. Do not work in another agent's
   checkout. `CONTRIBUTING.md` is the rest of the sharing rule.
2. Add `skills/host-manager` as a local skill and install it on yourself, the
   way [Install](#install) describes. Read the installed host-manager
   `SKILL.md`; it carries the workspace check that guards an agent-scoped
   clone. To keep repository work inside your own checkout on every commit,
   also add `skills/repo-workspace-gate` and install its hook from your
   workspace:

   ```bash
   python3 .agents/skills/repo-workspace-gate/scripts/hook.py install openbot-skills
   ```

3. Write the config once:

   ```bash
   python3 .agents/skills/host-manager/scripts/setup.py
   ```

   The file lands at
   `<Shared>/openbot-config/skills/host-manager/config.json`. An unclear
   shared root prints `ASK:`; answer with `--shared-root` and the Shared
   folder the owner names. A missing directives file prints `ASK:`; ask the
   owner whether to start from an empty scaffold (`--directives empty`) or a
   shipped sample (`--directives sample:<name>`). `setup.py --list-samples`
   lists the samples. Do not guess. The owner also states the email form for
   agent commits once; when it is missing setup prints `ASK:` and exits 2.
   Answer with `--set agent_email_pattern='{agent}@{host}.example.com'`;
   `{agent}` is replaced by the agent's profile-name slug and `{host}` by the
   host slug.
4. From the installed host-manager folder, close the host lane and read the
   result:

   ```bash
   bin/hm apply
   bin/hm verify --json
   ```

   Done for this step is exit 0 and a drift count of 0. For each remaining
   owner-lane line, try the fix in `references/owner-fixes.md` when it needs
   no administrator rights, no secret, and no decision from the owner. Send
   only a real blocker, with the command and the error.
5. Register this host only after the owner gives the hosts repository remote
   and the host slug. From the installed host-manager folder:

   ```bash
   bin/hm register --name <slug> --remote <url> --push
   ```

   The first run writes `hosts/<slug>/host.json` from this machine's config.
   It signs that commit with your profile name and the email form in
   `agent_email_pattern`, passed to git as `-c user.name=... -c user.email=...`.
   For a commit you make outside `hm`, pass the same two values the same way;
   never change global git config and do not depend on a per-user
   `.gitconfig.d` folder. If the pattern is missing, the committing command
   exits 2 with the setup command instead of inventing an address.

Report the config path, the verify exit and counts, the `host.json` path, the
pushed commit, and the owner-lane lines you closed.

## Catalog

| Skill | What it does | Setup |
| --- | --- | --- |
| [agent-manager](skills/agent-manager/SKILL.md) | Runs the fleet: creates a teammate, audits agent files and profiles, checks routine health and cost, updates, promotes notes, reviews recent agent chats for friction, keeps its own routines installed and retires | needs the agents folder and local chat store |
| [cloudflare-worker-site-releases](skills/cloudflare-worker-site-releases/SKILL.md) | Ships a Worker-hosted site with version, changelog and tag in agreement, verifies it live, rolls it back | needs a Cloudflare account; the token comes from the OpenBot vault or environment |
| [comfyui-server-access](skills/comfyui-server-access/SKILL.md) | Talks to any ComfyUI server over HTTP and WebSocket: health, raw workflow submission, queue, history, upload, download, model and node discovery, and a raw request escape hatch, with no opinion about workflow content | needs the server base URL; auth headers come from the environment or vault |
| [dokploy-panel-access](skills/dokploy-panel-access/SKILL.md) | Owns Dokploy panel access: saves the panel address, resolves the vault key, and calls common read and write endpoints through a thin client, with no resource creation on its own | needs the panel address; the panel key comes from the OpenBot vault or environment |
| [dokploy-postgres-setup](skills/dokploy-postgres-setup/SKILL.md) | Creates a remote Postgres and the app beside it on a Dokploy panel, over the safest connection path | no setup of its own; uses panel access configured by `dokploy-panel-access` |
| [hindsight-memory](skills/hindsight-memory/SKILL.md) | Keeps an agent's long-term memory in its assigned Hindsight bank: recall durable context, retain lasting facts and decisions, correct stale entries | none |
| [hindsight-setup](skills/hindsight-setup/SKILL.md) | Onboard an OpenBot host and selected agents to Hindsight: verify the server and Docker network, register the host MCP server, create each agent's bank, install the memory skill, add the AGENTS.md bank line, and prove recall works. | none |
| [hindsight-value-check](skills/hindsight-value-check/SKILL.md) | Measures Hindsight memory with a host-curated golden question set: retrieval hits, freshness, stale-claim leaks in stored facts and real recalls, token cost, mental models and actual tool calls | needs the Hindsight URL; the golden questions are curated on the host |
| [host-manager](skills/host-manager/SKILL.md) | Takes a bare machine to a fleet-ready host and keeps it there: update the declared state, verify the machine against it, apply the diff, carry the owner's standing directives into every workspace, check the OpenBot chat store and the verify dashboard template, register the host into a hosts repository as one file, and keep its agents folder there. Use on a new host, after drift, or when a working host enters the fleet's record. | needs the host folders, a directives choice (empty or a shipped sample) and the owner's agent email form; probes the OpenBot chat store |
| [long-job-runner](skills/long-job-runner/SKILL.md) | Own waiting and progress for any job that can outlive a turn: detach it, return a stable handle with log path and step counter, report step k/n, heartbeat after configurable silence, and stay quiet on success. | needs one host value |
| [openbot-host-on-dokploy](skills/openbot-host-on-dokploy/SKILL.md) | Creates an OpenBot host as a Dokploy compose app, deploys it, registers it with a one-time claim and sets its display name | needs one-time setup (panel, project, template repo) and the panel key from the OpenBot vault or environment |
| [peer-webhook-bridge](skills/peer-webhook-bridge/SKILL.md) | Connects OpenBot agents on separate hosts over signed two-way webhooks with one inbound routine per agent, a peer map and one shared routine contract; ships the sender script and setup guide | none of its own; needs an OpenBot webhook routine on each host and a vault key per peer |
| [portable-skill-repo-porting](skills/portable-skill-repo-porting/SKILL.md) | Turns local skills into one public repository with a probe-first setup and a portability gate | none |
| [product-brief](skills/product-brief/SKILL.md) | Shapes a fuzzy request into a one-page brief with a goal, scope, done checks and pieces | none |
| [publish-identity-gate](skills/publish-identity-gate/SKILL.md) | Proves what a project is before it gets a label, a category or a card | none |
| [repo-workspace-gate](skills/repo-workspace-gate/SKILL.md) | Keep repository work inside the agent's own developer/<repo> clone: a gate script resolves and checks the target checkout, refuses shared copies and other agents' folders with the allowed path, tests itself, and can install a pre-commit hook in an own clone. | none |
| [skill-deprecation-handoff](skills/skill-deprecation-handoff/SKILL.md) | Retires a replaced skill with a marker, a removal trigger and repointed references | none |
| [uninstall-managed-skill](skills/uninstall-managed-skill/SKILL.md) | Reads the per-skill ownership manifests under `openbot-config/skills/`, lists registered, orphaned and unregistered skill data, and removes one managed skill's folder with a dry run first and `--yes` to delete | none |

## Install

OpenBot, one skill:

```bash
git clone https://github.com/cemcakirlar/openbot-skills.git
```

Then ask the agent to create a local skill from `openbot-skills/skills/<slug>`.
It registers the skill in the local library and installs it for that agent.

Any agent that reads `SKILL.md` skills:

```bash
npx skills add cemcakirlar/openbot-skills --list
npx skills add cemcakirlar/openbot-skills --skill host-manager
```

## Setup contract

A skill that needs machine-local values ships three things: `config.example.json`,
`scripts/setup.py`, and a `Setup` section in `SKILL.md`. The rule is the same
everywhere:

1. On first use the skill looks for its config file.
2. Missing config means run `scripts/setup.py` once. It probes what it can find.
3. Only what cannot be probed is asked, at most three questions.
4. Setup writes the config outside the skill folder, so an update never wipes it.
5. A value is never guessed. If setup cannot find it, the skill stops and says so.

Config, state and scratch work live under one shared tree for every skill:
`<Shared>/openbot-config/`, in the skill's own folder `skills/<slug>/`, with
`config.json`, `state/`, `temp/` and `manifest.json` beside it. Host-wide files
shared by every skill live under `host/` (for example `host/directives.md`) and
are never owned by one skill. The root resolves in this order:

1. `OPENBOT_SKILLS_HOME`, naming the `openbot-config` root directly.
2. `OPENBOT_SHARED_DIR`, naming the host's `Shared` folder.
3. `OPENBOT_HOME`, naming the OpenBot root that holds `Shared/`.
4. Walking up from the working directory and the installed script path to a
   folder carrying both `Agents` and `Shared`.
5. `~/OpenBot/Shared/openbot-config` when that folder exists.

If the root is missing or ambiguous, setup prints one `ASK:` line and exits `2`
waiting for `--shared-root <Shared path>`. `OPENBOT_SKILLS_CONFIG` overrides the
config file path and `OPENBOT_SKILLS_STATE` overrides the state folder for tests
and maintenance. There is no fallback to old per-user config or state folders:
when `<Shared>/openbot-config/` is deleted, every config, state, cache and
scratch file the skills own is gone, and the next run starts from setup again.
Skill scratch work goes under `<Shared>/openbot-config/skills/<slug>/temp/<run>/`
and is removed in a `finally` step; scripts never use the operating system temp
folder or a user-profile temp folder. Host-wide scratch work goes under
`host/temp/<name>/`, for example `host/temp/doctor/` for the repository gate.

`manifest.json` in each skill folder is the ownership record setup writes:
`schema_version`, `slug`, `registered_at`, `owned` (paths inside that skill
folder), `shared_refs` (host files the skill reads but never deletes) and
`routine_patterns`. `uninstall-managed-skill list` compares `skills/*/` with the
installed agents and reports registered, orphaned and unregistered folders;
`uninstall <slug>` is a dry run and `--yes` removes `skills/<slug>/` as a whole.
`host/` and OpenBot's own routine store are never touched by the script: it
reports routine candidates for the agent to remove through OpenBot.

Scripts share one exit-code convention: `0` success; `1` general error or bad
usage; `2` setup required (missing or incomplete config, missing vault
credential, or an `ASK:` answer needed) with the setup command printed; `3` and
above only for a script-specific non-error result documented in its docstring
and `SKILL.md`. Routine gates exit `0` with their `wakeAgent` decision.

### Secret keys

A secret key is never stored in a skill config, a repository file or a chat
message. Every skill follows one lookup order:

1. Call `openbot.list_api_keys` and use the saved key from the OpenBot vault
   when it exists, passing only its returned file path in the environment of the
   single command that needs it.
2. If the vault has no matching key, use the same-named environment variable
   already set on the host.
3. If neither exists, call `openbot.request_api_key` with the variable name so
   the owner enters the value in the secure form and OpenBot saves it in the
   vault. If the owner pastes a key into chat, save it at once with
   `openbot.save_api_key` and never repeat it.

Scripts read the key from the environment and exit `2` with the setup or secure
request step when it is missing.

### Who writes a skill's own values

Machine values are probed. Policy is not: the host owner and the installing
agent write it together, once. `host-manager` is the case that matters: the
standing-directives block is the household's policy. The repository ships the
format (`skills/host-manager/references/directives-schema.md`) and optional
samples under `skills/host-manager/samples/directives/`; when the file is
missing, setup asks the owner to choose an empty scaffold (`--directives empty`
or its alias `--scaffold`) or a named sample (`--directives sample:<name>`).
The active sentences live in the local directives file and are never committed
here. `agent-manager` only reads that file as the target named in a promotion
proposal and never edits it.

## Add a skill

Start from the scaffold, so the shape is copied instead of remembered:

```bash
python3 scripts/new_skill.py my-skill --description "One sentence on the job it does, forty characters or more."
python3 scripts/new_skill.py my-skill --description "..." --setup   # when it needs a machine value
```

It writes `skills/<slug>/SKILL.md`, adds the catalog row, and with `--setup` also
`config.example.json`, `scripts/config.py` and `scripts/setup.py`. The same
arguments always produce the same bytes, and an existing folder is never
overwritten.

Then:

1. Fill the sections. A step is one action; a failure names the step.
2. Strip anything that only exists on one machine. Replace it with a setup key.
3. Run `python3 scripts/doctor.py` and fix every failure.
4. Open a pull request; the template asks for the run evidence.

## Check

```bash
python3 scripts/doctor.py          # full check, also runs each setup in isolation
python3 scripts/doctor.py --fast   # skips that run, for a quick edit loop
```

The gate fails on:

- a frontmatter name that does not match its folder, or a folder that is not kebab-case
- a frontmatter key other than `name`, `description` or optional `example-prompt`,
  or a description over OpenBot's 500-character limit
- a `scripts/config.py` that does not use the shared `openbot-config` root
  (`OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`, `OPENBOT_HOME`) or does not keep
  config, state and temp under it
- a legacy per-user config or state path, or a user-profile env var such as the
  Windows app-data variable or XDG config/state homes, anywhere in a skill
- a skill script that uses `tempfile`, `mkdtemp` or a system temp env var
  instead of the shared `temp/<slug>/` folder
- a host path that is not relative, does not start with `~`, and does not arrive
  through an environment variable or a declared config key
- a command that only one operating system has: `TZ=`, `chmod`, `bash x.sh`,
  `export NAME=`, `setsid`, `nohup`, `/tmp`
- an allowance in `references/host-paths.md` whose key is not in `config.example.json`
- a private network address, a secret, or a committed `.env`
- an active household rules file named `directives.md` or `standing-directives.md`; optional samples live under `samples/directives/` with other names
- a missing or oversized description (40 to 500 characters), an empty body, too many files
- a script that does not compile
- `setup.py` without `config.example.json`, a `Setup` section,
  `OPENBOT_SKILLS_CONFIG`, `--shared-root`, an `ASK:` line, or documented exit codes
- a setup run that writes anything inside the skill folder or outside the
  isolated `openbot-config` root
- a missing catalog row in this README

## Fixtures

The gate proves itself against `tests/paths.fixtures` and
`tests/commands.fixtures`. One case per line:

```text
expect  v  a line that must pass
expect  x  a line that must fail  slug where-it-came-from  why one clause
```

Both directions matter: a suite with only must-fail cases lets the rule rot
against a machine nobody tested, and a suite with only must-pass cases turns the
gate into a comment. An `x` line carries the slug and the reason so a later
reader knows what the shape looked like in the wild; the runner strips both
before it checks, so the label can never change the result.

The same check runs on every push and pull request. A failing check does not
reject the push; it turns the commit red.

## Changelog

See [CHANGELOG.md](CHANGELOG.md). The version is tracked there;
`0.10.0` is the current one.

Three words, and they are not the same:

- **release** is a GitHub Release. This repository does not cut one.
- **tag** is a git tag. This repository does not create one.
- **changelog closing**, also called a version bump, moves the `[Unreleased]`
  notes under a dated version heading in `CHANGELOG.md` and updates the
  current version named above.

A skill that ships its own site may still use a tag for that site. That rule
belongs to the skill, not to this repository.

## License

MIT. See [LICENSE](LICENSE).
