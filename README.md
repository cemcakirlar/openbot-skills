# openbot-skills

Portable skills for OpenBot agents, written for our own fleet but usable by
anyone: no host names, no private paths, no personal data. Anything a machine
has to know is asked once by the skill's own setup step and stored on that host.

## Catalog

| Skill | What it does | Setup |
| --- | --- | --- |
| [agent-manager](skills/agent-manager/SKILL.md) | Runs the fleet: creates a teammate, audits, updates, promotes notes, reviews recent agent chats for friction, keeps its own routines installed and retires | needs the agents folder, local chat store and a local directives file |
| [cloudflare-worker-site-releases](skills/cloudflare-worker-site-releases/SKILL.md) | Ships a Worker-hosted site with version, changelog and tag in agreement, verifies it live, rolls it back | needs a Cloudflare account; the token comes from the OpenBot vault or environment |
| [dokploy-resource-setup](skills/dokploy-resource-setup/SKILL.md) | Creates a remote Postgres and the app beside it on a Dokploy panel, over the safest connection path | needs the panel address; the panel key comes from the OpenBot vault or environment |
| [host-manager](skills/host-manager/SKILL.md) | Takes a bare machine to a fleet-ready host and keeps it there: update the declared state, verify the machine against it, apply the diff, then register the host into a hosts repository as one file. Use on a new host, after a machine drifts, or when a working host has to enter the fleet's record. | needs one host value |
| [local-skill-publishing](skills/local-skill-publishing/SKILL.md) | Publishes a settled skill edit as a new revision and proves every installed copy is current | none |
| [marketplace-skill-forking](skills/marketplace-skill-forking/SKILL.md) | Turns a read-only marketplace skill into one editable local copy, without two versions installed | none |
| [openbot-host-on-dokploy](skills/openbot-host-on-dokploy/SKILL.md) | Creates an OpenBot host as a Dokploy compose app, deploys it, registers it with a one-time claim and sets its display name | needs one-time setup (panel, project, template repo) and the panel key from the OpenBot vault or environment |
| [portable-skill-repo-porting](skills/portable-skill-repo-porting/SKILL.md) | Turns local skills into one public repository with a probe-first setup and a portability gate | none |
| [product-brief](skills/product-brief/SKILL.md) | Shapes a fuzzy request into a one-page brief with a goal, scope, done checks and pieces | none |
| [publish-identity-gate](skills/publish-identity-gate/SKILL.md) | Proves what a project is before it gets a label, a category or a card | none |
| [skill-deprecation-handoff](skills/skill-deprecation-handoff/SKILL.md) | Retires a replaced skill with a marker, a removal trigger and repointed references | none |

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

Config location is one standard for every skill:
`<config root>/openbot-skills/<slug>.json`, where the config root is `%APPDATA%`
on Windows, then `$XDG_CONFIG_HOME`, then `~/.config` (for example
`~/.config/openbot-skills/dokploy-resource-setup.json`). Override the full path
with the `OPENBOT_SKILLS_CONFIG` environment variable.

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
agent write it together, once. `agent-manager` is the case that matters: its
rules block is the household's policy, so the repository ships only the format
(`references/directives-schema.md`) and a scaffold with headings and empty
sections. The sentences are written into the local directives file and are never
committed here.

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
- a `scripts/config.py` that does not use the standard `openbot-skills/<slug>.json`
  location with the `%APPDATA%`, `$XDG_CONFIG_HOME`, `~/.config` order and `OPENBOT_SKILLS_CONFIG`
- a host path that is not relative, does not start with `~`, and does not arrive
  through an environment variable or a declared config key
- a command that only one operating system has: `TZ=`, `chmod`, `bash x.sh`,
  `export NAME=`, `setsid`, `nohup`, `/tmp`
- an allowance in `references/host-paths.md` whose key is not in `config.example.json`
- a private network address, a secret, or a committed `.env`
- a household rules file such as `directives.md`
- a missing or oversized description (40 to 500 characters), an empty body, too many files
- a script that does not compile
- `setup.py` without `config.example.json`, a `Setup` section, an
  `OPENBOT_SKILLS_CONFIG` override, an `ASK:` line, or documented exit codes
- a `config.py` that does not resolve `%APPDATA%`, then `$XDG_CONFIG_HOME`,
  then `~/.config`
- a setup run that writes anything inside the skill folder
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

See [CHANGELOG.md](CHANGELOG.md). A released version is a git tag;
`v0.5.0` is the current one.

## License

MIT. See [LICENSE](LICENSE).
