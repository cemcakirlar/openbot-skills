# AGENTS

Rules for anyone, human or agent, adding a skill to this repository.

## Layout

- One skill per folder: `skills/<slug>/SKILL.md`.
- `<slug>` is kebab-case and equals `name` in the frontmatter, so the same
  folder installs in OpenBot and in the `npx skills` CLI.
- No root `SKILL.md`. It shadows nested skills.
- Long command catalogs and reference tables go in the skill's `references/`,
  not in `SKILL.md`. Keep `SKILL.md` readable in one sitting.

## Portability

This repository is public and host-agnostic. Before a skill is committed:

- No absolute path from one machine: no home directory, no mounted volume, no
  drive letter. Use `~`, a relative path, or a config key.
- No host name, user name, internal repository name, agent id or chat id in
  the procedure. Those are values, not text.
- No credentials, tokens, cookies, `.env` files or exports of a database.
- Personal examples are fine when anonymized. A lesson keeps its value without
  the name of the project it came from.

## Setup contract

If a skill needs a machine-local value, ship `config.example.json` and
`scripts/setup.py`, and add a `Setup` section to `SKILL.md`:

- Setup probes first, asks second, at most three questions.
- Setup writes `~/.config/openbot-skills/<slug>.json`, never a file inside the
  skill folder, so an update cannot erase it.
- The skill reads its config on every run and stops with a clear message when a
  value is missing. It never guesses a path, a port or a time.

## Before you push

- `python3 scripts/doctor.py` passes.
- The skill was run at least once on a real machine after the last edit, and the
  result is written in the pull request.
- The catalog row in `README.md` names the skill and says whether it needs setup.

## Do not

- Do not copy an installed skill back into this repository. The installed copy
  is an artifact; edits happen here and are installed again.
- Do not keep two versions of one procedure under different names. If a host
  needs a variant, that is a config value or a fork, not a second skill.
