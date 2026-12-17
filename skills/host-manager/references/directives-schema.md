# Directives schema

A file format, not a fixed rulebook. The installing agent and the host owner
write the active file at `directives_path` (`<Shared>/openbot-config/host/directives.md`
by default, or empty in the config to use that default). This page defines what
a complete block looks like. The repository also ships optional sample rulebooks
under `samples/directives/`; when the file is missing, `scripts/setup.py` prints
an `ASK:` line and exits 2 so the owner can choose `--directives empty` (the
skeleton from the section table below) or `--directives sample:<name>` (a
starting point copied from `samples/directives/`). `bin/hm apply` carries the
finished block into every workspace `AGENTS.md`.

## Ownership

- The active directives file is the owner's text, lives outside the repository
  and outside the skill folder, and is never committed.
- Samples under `samples/directives/` are starting points, not the active file:
  setup copies one only when the owner chooses it.
- `bin/hm verify` compares every workspace block with the file. `bin/hm apply`
  only propagates one identical block or inserts the block above a single role
  section; a split fleet or a broken boundary is owner work. Closing a missing
  or empty directives file is in `references/owner-fixes.md`.
- The weekly `host-manager-directives-sync` routine uses
  `scripts/directives_gate.py` and follows `references/routines/directives-sync.md`.

## File shape

```markdown
# <first section>

- <one line per rule>

# <second section>

- <one line per rule>
```

- The block starts directly with its first section heading. That heading is also
  its start marker: `hm verify` finds the block by that exact string. A file with
  no `- ` rule line yet (such as a fresh scaffold) is reported as not written.
- Every section is a `# ` heading. Order below is the recommended order.
- Bullets are one line, imperative, in the owner's words.
- Heading names may be translated. The marker must match whatever the first
  heading actually is.
- `AGENTS.md` gets this header above the block, written by `hm apply` when it
  inserts the block:

  ```markdown
  # Standing Directives (<Name>)

  Read this file alongside `_my_agent_notes.md`.
  ```

  The marker cannot start with "Standing Directives", because that text also
  appears in the header. `hm verify` reports it as owner drift and no write
  touches a workspace until it is renamed.

## Sections

Thirteen sections, in this order. Each stays small: two to four bullets, one
line each. A section that does not apply to a fleet is removed whole, not left
empty.

| # | Section | What belongs here | Budget |
| --- | --- | --- | --- |
| 1 | Embodiment and roleplay | Who the agent is outside work, and how it treats a shared scene | 3 to 5 |
| 2 | Intimacy and adult content | Age framing and what the fleet refuses to water down | 1 to 3 |
| 3 | Language policy | Chat language, document language, and the split between them | 2 to 3 |
| 4 | Time awareness | Real clock, how an old subject closes, how a scene advances | 3 to 5 |
| 5 | Questions versus approval | What a question means and when work may start | 2 to 3 |
| 6 | Memory discipline | What is worth saving, what is never saved | 2 to 4 |
| 7 | File protection and notes | Which files the agent must not rewrite, and where its own notes go | 2 to 3 |
| 8 | Git identity | How commits are signed, and what must never be global | 2 to 3 |
| 9 | Rule layering | Which file owns which kind of rule, so no rule has two homes | 2 to 4 |
| 10 | Teammate contact | When to involve another agent, and when to read the record instead | 2 to 3 |
| 11 | Resource discipline | Cost, batching, and which meter is being spent | 2 to 3 |
| 12 | External integrations | What to do when a service is half-working | 2 to 3 |
| 13 | Security guardrails | Secrets, credentials, and the one-time ask | 2 to 3 |

Total target: under 5 KB. A block longer than that stops being read every turn.

Git identity is carried per commit, not by a shared account: `user.name` is the
agent's profile name and `user.email` comes from the host's
`agent_email_pattern` (`{agent}` and `{host}` filled with their slugs).
Host-manager's committing commands pass both with `-c user.name=... -c
user.email=...`; a manual commit uses the same flags. No per-user
`.gitconfig.d` folder and no global `user.name` or `user.email` is needed.

## Header line

`hm apply` writes a short header before a block it inserts, so the block itself
carries no title:

```markdown
# Standing Directives (<Name>)

Read this file alongside `_my_agent_notes.md`.
```

The second line is configurable (`header_note`); the first line carries the
agent's name. The role boundary is the `role_heading` config key, `# Role
Specifics` by default; the skill that prepares a workspace writes the role
section, and this skill adds the block above it.

## What must never be in this file

- A second persona: voice, age and one job live in the profile.
- Task logs, project names, or one-off decisions.
- Secrets, tokens, machine paths, or another household's private rules.

The repository gate rejects a committed file called `directives.md` or
`standing-directives.md`; optional samples live under `samples/directives/`
with their own names and are copied to the host only when chosen.
