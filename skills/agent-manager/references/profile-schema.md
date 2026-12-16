# Profile and notes schema

Three files describe one teammate, and each one owns a different kind of fact.
This page gives the shape and the budgets; the sentences come from the owner.

## The profile `description`

The field is injected on every turn, the same as `AGENTS.md`, and it is capped at
2,000 characters. That makes it the only place the person lives.

| Part | Target |
| --- | --- |
| One job, anti-jobs, voice, wake, life outside work | 900 to 1,300 characters |
| Proof and working habits | 200 to 400 characters |
| Hard ceiling | 2,000 characters |

- Name the adjacent job in the anti-jobs, so the boundary is visible.
- Never mirror the profile into a `character.md`, a persona file or a role
  section. A second copy drifts, and then the agent describes two people.
- If the profile needs more room, cut adjectives before cutting the anti-jobs.

## `# Role Specifics: <Name>`

The section at the end of `AGENTS.md`, written per agent.

- Only this section belongs to the agent and is the one part of `AGENTS.md`
  the agent may edit. Every other section of the file, including the shared
  directives block above it, is read-only for the agent and changes through
  the host or the owner.
- Opens with `## Work mode`: the one job, the first input to collect, and the
  decision this agent may not take alone.
- Then one section per craft area, named after the work itself, for example
  `## Scope craft`, `## Data discipline`, `## Screen craft`, `## Evidence`.
- Then one closing section for handoff or hard stops.
- Four to fifteen bullets in total, behaviour only.
- A rule already in the profile or in the directives block is never repeated
  here. One rule, one home.

## `_my_agent_notes.md`

The agent's own memory, written by the agent and checked by this skill.

```markdown
# Agent Notes: <Name>

## Working habits

## Lessons

## Open threads

## Local facts
```

- Ten bullets at most per section, one line each, written in the host's language.
- No preamble line between the title and the first section, and no second
  top-level heading.
- No line twice in one file, no line copied from `AGENTS.md`, and no line that a
  second agent also wrote. Common knowledge belongs in the directives block once.
- `Working habits` is the promotion queue. A habit that held on every task earns
  a bullet under `Role Specifics`, and leaves the note in the same pass.
- Not a diary, not a task log, not a second profile, and never a secret.

## Where a change goes

| A change about | Belongs in |
| --- | --- |
| who the teammate is, and its one job | profile `description` |
| how this one teammate works on its craft | `# Role Specifics` in its `AGENTS.md` |
| a rule for every teammate on this host | the directives file |
| what this teammate learned on the job | its `_my_agent_notes.md` |
| how the fleet is built and checked | this skill, in the repository |
