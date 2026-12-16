---
name: portable-skill-repo-porting
description: "Turns a set of local agent skills into one public repository where the source is host-agnostic: host paths, internal repo names and owner-specific policy are stripped, a probe-first setup configures each installing host, a portability gate blocks leaks, and the config lives outside the skill folder so updates never erase it. Use when skills must be shared with another machine, published, or kept in one place instead of two."
---

# Portable skill repo porting

Outcome: one public repository of skills. The source carries no host detail, any
installing agent configures itself from what it can probe, and the same folder
installs both in OpenBot and in a generic `SKILL.md` CLI.

## 1. Pick the shelf before writing anything

One repository holds the skills you wrote. Host-state repositories (personas,
agent notes, machine configs) stay separate.

- Two homes for one skill drift the moment one is edited. A skill lives in the
  portable repo, and a host clone is an artifact of it.
- Skills taken from someone else stay out, unless you forked one to change its
  behaviour. Then the fork is yours and belongs here.
- A repo that mixes both audiences forces the catalog to describe private setup
  to public readers.

## 2. Fix the install contract first

- `skills/<slug>/SKILL.md`, and `<slug>` is kebab-case and equals the `name` in
  the frontmatter. This one rule makes the folder installable by every harness,
  which is why it is fixed before any content moves.
- No root `SKILL.md`: it shadows nested skills in some installers.
- Keep `SKILL.md` readable in one sitting; long tables go to `references/`.
- Write `AGENTS.md` in the repo with the portability rules, so a contributor
  reads the constraints without asking.

## 3. Build the gate before the first port

`scripts/doctor.py`, standard library only, checking each skill folder:

- folder name equals frontmatter `name`, kebab-case
- frontmatter carries only `name`, `description` and optional `example-prompt`
- description present, 40 to 500 characters (OpenBot's limit)
- path safety as an allowlist, never a list of machines: a path passes when it
  is relative, starts with `~`, or arrives through an environment variable or a
  declared config key. A blocklist of known hosts can never finish, because each
  new machine brings a new one.
- one declared place for the mounts that must stay, one line per mount naming
  the config key behind it, and the gate fails when that key is missing from
  the example config. An exception with no key is the same blocklist, one line
  longer. Resolve the path at install time first, so the file stays empty: an
  allowance is for a mount that cannot be resolved, not for a path nobody
  wanted to move.
- POSIX-only commands: `TZ=`, `chmod`, `bash x.sh`, `export NAME=`, and a temp
  path written as one fixed folder. They exist on one platform, and the OS
  assumption usually sits in the prose, so a check that reads only scripts sees
  none of it.
- no secret pattern: provider tokens, private keys, `key = "value"` shaped
  strings
- no `config.json` or `.env` committed, no policy file such as `directives.md`
- file count and total size under the bundle limit
- a catalog row in `README.md` pointing at the skill
- a fixture file of cases marked must-pass or must-fail, run by the gate itself.
  Only-failing samples rot silently, and only-passing samples make the gate a
  comment. Real lines from a second host are the cheapest honest cases; replace
  its ids and folder names, keep the shape.
- exit 1 with one line per failure

Wire the same script to CI on push and pull request. On a public repository the
standard runner is free, so the gate costs nothing. A failing gate does not
reject a push: it marks the commit red afterwards, which is enough while one
person pushes.

Port the two easiest skills first. They prove the folder format and the gate
before the hard skill exposes a missing rule.

## 4. Port one skill at a time

Copy into `skills/<slug>/`, then remove every detail that exists on one machine
only:

| Strip | Replace with |
| --- | --- |
| absolute path of a store, repo or workspace | a config key with a default |
| host name, internal repo name, agent or chat id | a value the setup probes |
| owner's policy sentences | a schema file plus a local file, see step 8 |
| a named incident, project or person | the same lesson, anonymized |

Keep the lesson: a rule that came from a real failure keeps its evidence, minus
the identifying detail. Anonymizing is editing, not deleting.

## 5. Setup contract: probe, then ask

Every skill that needs a machine value ships `config.example.json` and
`scripts/setup.py`.

1. Probe: environment variable, then existing config, then the shared root
   resolved from `OPENBOT_SKILLS_HOME`, `OPENBOT_SHARED_DIR`, `OPENBOT_HOME`, a
   walk up to an OpenBot root with `Agents` and `Shared`, and
   `~/OpenBot/Shared/openbot-config` when it exists, then a scan for the shape
   the value has (a folder whose children match the expected pattern).
2. Exactly one candidate means write the config and continue.
3. Zero or several candidates print one `ASK:` line with the command to supply
   the value, and exit `2` (setup required).
4. Never guess a path, a port or a host. A guessed value fails later, far from
   the setup, and looks like a different bug.
5. Ask at most three questions, and only for what cannot be probed.

Store the config outside the skill folder in the shared standard:
`<OpenBot>/Shared/openbot-config/skills/<slug>/config.json` with the resolver
and `OPENBOT_SKILLS_CONFIG` override described in step 6. A config inside the
folder is erased by the next update, which turns one broken install into a
silent one.

## 6. Scripts read the config every run

- Every skill stores its config, state and scratch work under one shared tree:
  `<Shared>/openbot-config/skills/<slug>/` (`config.json`, `state/`, `temp/`,
  `manifest.json`). Host-wide files live under `<Shared>/openbot-config/host/`
  and are never owned by one skill. The root resolves from `OPENBOT_SKILLS_HOME`, then
  `OPENBOT_SHARED_DIR`, then `OPENBOT_HOME`, then walking up from the working
  directory and the running script to an OpenBot root with `Agents` and `Shared`,
  then `~/OpenBot/Shared/openbot-config` when it exists. An ambiguous or missing
  root prints `ASK:` and exits 2 waiting for `--shared-root <Shared path>`.
  `OPENBOT_SKILLS_CONFIG` and `OPENBOT_SKILLS_STATE` override paths for tests and
  maintenance. Never inside the skill folder and never under a per-user config or
  state folder: deleting `<Shared>/openbot-config/` must remove every trace the
  skill owns, and no legacy folder is read as a fallback.
- Missing config prints the setup command and exits `2` (setup required), not
  the generic error code `1`; bad usage is also `1`. `3` and above are reserved
  for a script's documented non-error result such as drift or no messages.
- Document the exit codes in the script docstring and in `SKILL.md`: the agent
  reads the code before it reads the output.
- Keep scripts dependency-free when possible; a portable skill cannot assume a
  package is installed.

## 7. Anything that writes must be idempotent

- Same input produces the same bytes, and a second run writes nothing.
- Add a `--check` mode that reports drift and changes nothing; use it in reviews
  and after a pull.
- A generator that appends instead of replacing creates drift that no diff
  shows, because each run grows the file by one more block.
- Deterministic output is the proof: hash the file before and after the second
  run and say they match.

## 8. Policy is schema in the repo, sentences on the host

When a skill carries household rules, preferences or private conventions:

- Publish the format: section names, order, what each section carries, a bullet
  budget.
- Setup offers an empty scaffold or named starting-point samples, asks the owner
  which to use, and refuses to overwrite an existing file.
- Optional samples are clearly marked starting points, never the active policy;
  setup copies one only when the owner chooses it.
- The owner and the installing agent own the active sentences on the host.
  Publishing an active policy file makes the repo a second source and exposes
  policy that was never meant to leave the machine.

## 9. Verify from a clean clone, never from the source folder

```bash
git clone <repo> <run-dir>/<name>-test
cd <run-dir>/<name>-test && python3 scripts/doctor.py
cd skills/<slug> && OPENBOT_SKILLS_HOME=<run-dir>/config python3 scripts/setup.py
OPENBOT_SKILLS_HOME=<run-dir>/config python3 scripts/<entry>.py <real arguments>
```

Make `<run-dir>` with `python3 scripts/scratch.py new` from this skill's folder;
it creates `<Shared>/openbot-config/skills/portable-skill-repo-porting/temp/<run>/`
and prints the path, and `python3 scripts/scratch.py clean <run-dir>` removes it
in a `finally` step. It never uses an operating system temp folder or a fixed
path outside the shared root; if the root is missing or ambiguous, answer with
`--shared-root <Shared path>`. Testing in the source folder hides a missing file
and an absolute path that happens to resolve there. Point the config at the
isolated `OPENBOT_SKILLS_HOME` inside the run folder so the test never overwrites
the real host config and leaves nothing behind.

## 10. Test the failure paths

For each guard, run it once and record the exit code:

- no config, so the setup message appears
- a wrong path, so the probe fails cleanly instead of crashing
- a missing store or table
- ambiguous candidates, so the single question appears
- a guard that must refuse, such as a second copy of a persona file

An untested guard is a comment.

## 11. Publish and verify the remote

1. Commit with one skill or one contract change per commit.
2. Push, then read the workflow run result, not the local status.
3. List the remote tree and confirm the files that should be there.
4. Report the repository URL, the skills inside it, and the check result.

## 12. Migrate installed copies last

- Install the repository version only after it passes the gate and the clean
  clone test.
- A library entry is an artifact, not a source. Editing it is how two versions
  appear.
- Old library entries belong to the owner, who removes them from the panel. Do
  not delete library folders with shell commands: the app's records and the
  folders must move together.
- On another host, the same repository is cloned once, then each skill is
  registered from its folder. No file copying between machines.

## 13. Keep it single-source afterwards

- Edit in the repo, publish a revision, install the revision.
- When one host needs a different value, add a config key. When one host needs
  different behaviour, that is a fork with a recorded reason, not a second copy
  of the same skill.
- A skill that turns out to be mostly host detail does not travel. Say so and
  keep it local, instead of shipping a generic-looking skill that fails on the
  next machine.

## Done means

The repo's gate passes on a clean clone, every ported skill was run once from
that clone, each failure path returns its documented exit code, the remote tree
matches the local one, and no host path, internal name, secret or policy
sentence is in the source.
