# Designer notes

Why this skill keeps its rules outside the repository, how the block is applied,
and the budgets that keep a profile readable.

## Rules live on the host, not in the repo

- The block is policy: it says how this household treats embodiment, language,
  time, memory and money. It is not generic advice, so it is never committed.
- Format is open, content is local. `references/directives-schema.md` defines the
  sections; the sentences are written by the owner together with the installing
  agent into `~/.config/openbot-skills/agent-designer/directives.md`.
- One source per block copy. Re-applying and refreshing are idempotent: the same
  directives file always produces the same bytes in `AGENTS.md`.
- The block belongs in `AGENTS.md`, never in the profile `description`. The
  profile field is capped and loaded every turn; a rules block would crowd the
  person out of it.

## Why not a second persona file

- The profile is injected on every turn, exactly like `AGENTS.md`. Nothing else
  needs to be read for the agent to know who it is.
- So the person lives in the profile only: name, age, voice, one job, how it
  works, what it never does, life outside work, whether it speaks unprompted.
- A `character.md`, `persona.md` or `karakter.md` becomes a second copy, the two
  drift, and the agent starts describing two different people.
- This is enforced by the script, not by memory: it exits 3 and lists the file
  when the workspace holds such a sheet. A clean exit 0 proves none survived.

## Block order and budget

- Marker: the block's first heading is also its start string. The refresh step
  splits on it and on `# Role Specifics`, so both must appear exactly once.
- Order matters only for reading, but keep it stable across the fleet: the
  refresh step compares body hashes and reports drift between agents.
- Target under 5 KB. Long blocks stop being read and start being skimmed.

## Profile budget

| Part | Target |
| --- | --- |
| Persona: job, anti-jobs, voice, wake, life | 900 to 1,300 characters |
| Proof and working habits | 200 to 400 characters |
| Hard ceiling | 2,000 characters |

If a profile needs more, cut adjectives before cutting the anti-jobs.

## Role Specifics

- `# Role Specifics: <Name>`, then `## Work mode` (one job, first input, which
  decision the agent may not take alone), then one section per craft area, then
  handoff or hard stops.
- Four to fifteen bullets, behaviour only.
- A rule already in the profile or in the standing block is never repeated here;
  a rule lives in one place.
- Promotion is one move: a habit leaves `Working habits` in the same pass that
  its rule lands in `Role Specifics`.

## Verification habits

- Read the live profile back after every create and every profile change. The
  create result is not evidence.
- Open the file you were told was written. A teammate's "done" is a claim.
- Check the shape mechanically where possible: section order, bullet count,
  duplicated lines, block hash across agents.
