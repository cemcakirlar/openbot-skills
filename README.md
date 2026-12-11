# openbot-skills

Portable skills for OpenBot agents, written for our own fleet but usable by
anyone: no host names, no private paths, no personal data. Anything a machine
has to know is asked once by the skill's own setup step and stored on that host.

## Catalog

| Skill | What it does | Setup |
| --- | --- | --- |
| [agent-chat-healthcheck](skills/agent-chat-healthcheck/SKILL.md) | Finds user friction in local agent chats and proposes skills, agents or routines from it | needs the local chat store |
| [agent-designer](skills/agent-designer/SKILL.md) | Designs, creates and verifies a teammate: profile fields, intake, rules block, notes | needs the agents folder and a local directives file |
| [local-skill-publishing](skills/local-skill-publishing/SKILL.md) | Publishes a settled skill edit as a new revision and proves every installed copy is current | none |
| [marketplace-skill-forking](skills/marketplace-skill-forking/SKILL.md) | Turns a read-only marketplace skill into one editable local copy, without two versions installed | none |
| [portable-skill-repo-porting](skills/portable-skill-repo-porting/SKILL.md) | Turns local skills into one public repository with a probe-first setup and a portability gate | none |
| [publish-identity-gate](skills/publish-identity-gate/SKILL.md) | Proves what a project is before it gets a label, a category or a card | none |
| [shared-branch-pr-flow](skills/shared-branch-pr-flow/SKILL.md) | Keeps several hands on one base branch without losing commits | none |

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
npx skills add cemcakirlar/openbot-skills --skill shared-branch-pr-flow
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

Config location: `~/.config/openbot-skills/<slug>.json`, override with the
`OPENBOT_SKILLS_CONFIG` environment variable.

### Who writes a skill's own values

Machine values are probed. Policy is not: the host owner and the installing
agent write it together, once. `agent-designer` is the case that matters: its
rules block is the household's policy, so the repository ships only the format
(`references/directives-schema.md`) and a scaffold with headings and empty
sections. The sentences are written into the local directives file and are never
committed here.

## Add a skill

1. `skills/<slug>/SKILL.md`, folder name equal to `name` in the frontmatter.
2. Strip anything that only exists on one machine. Replace it with a setup key.
3. Run `python3 scripts/doctor.py` and fix every failure.
4. Add a catalog row above.

## Check

```bash
python3 scripts/doctor.py
```

The same check runs on every push and pull request. It fails on a frontmatter
name that does not match the folder, an absolute path, a secret, a missing
description, or an oversized skill.

## License

MIT. See [LICENSE](LICENSE).
