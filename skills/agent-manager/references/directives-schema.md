# Directives schema

A file format, not a rulebook. The installing agent and the host owner write the
actual sentences together, once, into the file at `directives_path`. Nothing in
this repository carries rule text: this page defines only what a complete block
looks like.

## File shape

```markdown
# <first section>

- <one line per rule>

# <second section>

- <one line per rule>
```

- The block starts directly with its first section heading. That heading is also
  its start marker: the refresh step finds the block by that exact string.
- Every section is a `# ` heading. Order below is the recommended order.
- Bullets are one line, imperative, in the owner's words.
- Heading names may be translated. The marker must match whatever the first
  heading actually is.
- `AGENTS.md` gets this header above the block, written by the script:

  ```markdown
  # Standing Directives (<Name>)

  Read this file alongside `_my_agent_notes.md`.
  ```

  The marker cannot start with "Standing Directives", because that text also
  appears in the header. The script refuses it.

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

## Header line

The script writes a short header before the block, so the block itself carries
no title:

```markdown
# Standing Directives (<Name>)

Read this file alongside `_my_agent_notes.md`.
```

The second line is configurable (`header_note`); the first line carries the
agent's name.

## What must never be in this file

- A second persona: voice, age and one job live in the profile.
- Task logs, project names, or one-off decisions.
- Secrets, tokens, machine paths, or another household's private rules.

The repository gate rejects a committed file called `directives.md` or
`standing-directives.md` for exactly that reason.
