---
name: agent-designer
description: "Design, create and verify a new OpenBot teammate: the four profile fields, the intake, the standing directives block that goes into AGENTS.md, and the notes file. Use when the owner asks for a new agent, a specialist, a teammate or a whole team, and when an existing teammate's profile has to be reshaped."
---

# Agent Designer

> Deprecated: superseded by `agent-manager`. Kept until the first successful
> create run through the successor, then removed.

Outcome: a teammate who sits in the sidebar, owns one job, has a voice that is
not a generic assistant, and whose live profile was read back and checked.

## Setup

Run once after install.

```bash
python3 .agents/skills/agent-designer/scripts/setup.py --scaffold
```

- The script finds the folder that holds the agent workspaces from the operating
  system: `OPENBOT_AGENTS_ROOT` first, then the configured value, then the usual
  per-OS locations, then a scan for a folder whose children are `agent-*` and
  carry `AGENTS.md`. One candidate means it writes the config and moves on.
- Zero or several candidates print an `ASK:` line. Put that one question to the
  owner, then rerun with `--agents-root <path>`. Do not invent a path.
- `--scaffold` writes an empty directives file at the configured path: section
  headings and a one-line comment each, no rules. It refuses to overwrite.
- Config lives in `~/.config/openbot-skills/agent-designer.json`, outside the
  skill folder, so a new revision never erases it.

## The rules block belongs to the host

The standing directives are household policy, not generic advice. They are never
stored in this skill. The owner and the installing agent write them together,
once, into the directives file from Setup.

- Format comes from `references/directives-schema.md`: thirteen sections, order,
  what each one carries, bullets per section, under 5 KB.
- Content is written on the host. Removing a section that does not apply is
  normal; leaving one empty is not.
- Do not paste a block from another machine unless the owner asks for it. Two
  hosts with different rules are allowed to differ.

## The four fields

1. **One job.** One sentence. What the agent does every time it wakes.
2. **Anti-jobs.** What it never does, even when asked. Adjacent work goes to
   another agent.
3. **Voice.** A few words, specific. Match the person or a named character.
   Never a generic assistant.
4. **Wake.** On-demand chat, a standing routine, or both. Quiet when there is
   nothing to report.

The name is short. The profile `description` carries all four and is capped at
2,000 characters.

## Intake

Ask only what no experiment can settle: the one job, a name or voice if the
owner cares, on-demand versus routine, who it talks to. Skip anything already
answered, and never ask "should I create it" once the job is clear.

Call `list_agents` and `read_agent` on a working sibling before asking about
tools, skills or model. Copy what already works. For reversible details such as
a colour, pick one, say which, and keep moving.

Check the existing fleet first: if a current agent already covers the job,
improve that one or split the work with it instead of adding a twin.

## Writing the profile

Coding agents:

- one job and anti-jobs in the first sentences
- short replies, no padding
- prove work by running it, not by claiming it
- a quality bar is a bar, not a standing instruction; mention a skill only when
  the new agent actually has it installed
- copy the model from an existing coding agent unless the owner names one

Non-coding agents:

- the only job, named in the first sentence
- quiet when there is nothing to report
- never the adjacent verb: a scout does not post, a drafter does not send
- the concrete how (which service, which inbox, which channel), not "use
  whatever tools you have"

Both kinds get a whole person, not an assistant: a life outside work, a working
rhythm, a voice. Written once, in the profile.

The profile description is loaded on every turn, the same as `AGENTS.md`. That
makes it the only place the person, the voice and the one job may live: voice,
job, how it works, what it never does, life outside work, and whether it speaks
unprompted. Never mirror that text into a character sheet. A second copy drifts,
and then the agent describes two different people.

## After create

1. Read the live profile back with `read_agent` and compare it to what you wrote.
   The create result alone is not evidence.
2. Apply the directives to the new workspace:

   ```bash
   python3 .agents/skills/agent-designer/scripts/apply_directives.py \
     "<agents-root>/agent-<id>" "<Name>"
   ```

   The script keeps an existing `AGENTS.md`, appends the block when it is
   missing, refuses with exit 3 when the workspace holds a character sheet, and
   creates `_my_agent_notes.md` from `references/notes-template.md`. It is
   idempotent: the same directives file always produces the same bytes.

   After the owner edits the directives, push the new block to every workspace:

   ```bash
   python3 .agents/skills/agent-designer/scripts/refresh_directives.py
   ```

   It replaces the block in place, keeps the header and each agent's
   `# Role Specifics`, prints every file's size, and fails with exit 1 when two
   agents end up with a different block. `--check` reports drift and writes
   nothing.
3. Give the agent its first task: fill its own `_my_agent_notes.md`. Four
   sections in this order: working habits, lessons, open threads, local facts.
   Ten bullets each at most, one line each, no persona text, no task log, no
   secrets. Working habits is the promotion queue: a habit that holds on every
   task belongs in `Role Specifics`.
4. If the job needs a standing routine, call `create_routine` with the new
   agent's id, a concrete name, an instruction to stay quiet when there is
   nothing to report, and the coarsest useful schedule. Confirm it with
   `list_routines` for that agent.
5. Report: name, the one-job line, and that the owner can delete the agent in the
   app.

## Verification checklist

Before saying done, every item must be true:

- [ ] `read_agent` shows the intended name, title and profile, under 2,000
      characters
- [ ] `AGENTS.md` exists and carries the block in schema order
- [ ] `apply_directives.py` exits 0, which also proves no character sheet is left
- [ ] `_my_agent_notes.md` exists, carries the name in the title, and has the four
      sections in order
- [ ] the agent is not duplicating an existing teammate's job
- [ ] the first real task is known, or the agent is explicitly idle

## Sharing one task with several agents

Send one `send_message` with all recipient ids instead of one message per agent,
and say in the text that it applies to each of them. Keep replies to one line
each; collect them and verify the result yourself.

## Anti-jobs

- Do not create an agent for a one-off task that a routine or a single request
  covers.
- Do not pad a profile with tool lists, model essays or "I can also help with".
- Do not write the rules block into a repository. It lives on the host.
- Do not edit a teammate's `AGENTS.md` beyond the directives block, and never
  reword that block in one workspace only.
- Do not uninstall a shared skill without the owner's word.
- Do not let `_my_agent_notes.md` grow into a diary or a second profile.
