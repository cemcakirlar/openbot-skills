# Changelog

Notable changes to this repository. The format follows Keep a Changelog, and a
released version is a git tag `vMAJOR.MINOR.PATCH` on `main`.

Version meaning here:

- **major**: the install contract or folder layout changes, so an installed copy
  must be reinstalled.
- **minor**: a skill is added, or a rule in `AGENTS.md` gains a new check.
- **patch**: wording, a bug in a script, or a check that was wrong.

A skill's own revision number is separate: it lives in the skill name in
OpenBot's library and moves when that one skill is republished.

## [Unreleased]

### Added

- `agent-manager` ships the routine it owns instead of leaving it to memory:
  `references/routines/notes-promotion.md` holds the definition, and
  `scripts/routine_spec.py` renders the exact `create_routine` arguments, installs
  the check script into a workspace, and compares a live routine with the spec
  field by field. The live instruction is a short pointer to the spec file, so
  editing the wording never means editing six installed routines. `--verify` reads
  both the saved create result and a `list_routines` result, and `--selftest`
  proves that on four cases with no live routine at hand. Routine names
  now carry the skill that owns them, as in `agent-manager-notes-promotion`, so the
  next install finds the routine instead of creating a second one.
- `scripts/notes_gate.py` is the check script a notes routine runs first. It
  fingerprints every `_my_agent_notes.md`, every `AGENTS.md` and the directives
  file, and prints `{"wakeAgent": false}` when none of them changed, so a
  standing notes pass costs nothing until a file moves.
- `agent-manager` runs a teammate's whole life instead of one moment: create
  from a brief, audit the fleet in one table, change a profile, skill or routine,
  promote a habit out of a note, and retire an agent with its work moved first.
  The create flow and the host-directives contract are carried over from
  `agent-designer`, which is now deprecated.

### Deprecated

- `agent-designer` is superseded by `agent-manager` and carries the same rule set.
  It stays in the catalog until one real create run has passed through its
  successor, then it is removed. Do not install both for the same agent: two
  skills that claim the same job make the match ambiguous.

### Fixed

- `fleet_window.py` listed only agents that wrote in the window, so a silent
  agent vanished from the audit instead of showing up as a finding: no block, no
  name, exit 0. Every known agent now gets a bucket, quiet ones end the text as
  `silent (n with no messages in window): ...`, JSON marks them `"silent": true`,
  and a single quiet agent comes back with exit 3 instead of an empty report.
- `fleet_window.py` no longer lets a bad input look like silence: `--since` and
  `--until` are parsed as ISO times, a reversed window is an argparse error, and
  `--chars` below 1 is clamped where it used to lengthen the text and invent a
  message.
- A message whose thread row is missing is reported as unattributable in a
  warning line instead of disappearing into the silent list. Agents that share a
  name, an unknown `--agent` id, a numeric name and a name with a line break each
  give one honest line. A missing store exits 2 as `SKILL.md` always said, not 1
  with a traceback.

## [0.6.2] - 2026-12-12

### Added

- Fourteen fixture cases from a second corpus: ten red lines measured on this
  gate, one per shape, and two pairs that separate a route from a container path.
  The corpus reports 35 findings across 18 skills in total; ten covers every
  shape once, which is what a fixture file is for.

### Fixed

- `app` and `workspace` are container roots and also the first word of a web
  route. An HTTP method in front of the token decides which one it is, so
  `GET /app/dashboard` passes while `WORKDIR /app/dashboard` fails.

## [0.6.1] - 2026-12-12

### Fixed

- The absolute-path pattern skipped a path beside a quote, a backtick, a bracket
  or a brace, which is exactly how skill text writes one. Four backticked paths
  on a second host went unseen while their bare-prose twin was caught. The
  lookbehind now skips only what makes a token relative: a word character, a
  dot, a slash, a backslash or an environment sigil.
- Widening the net needs three filters, or the gate flags routes and regular
  expressions as host paths. A token after `.` is relative, a token carrying a
  regex metacharacter is a pattern, and a first segment outside the top-level
  roots is a route, a slash command or a placeholder. The root list is closed,
  so it is not a blocklist of machines. A UNC token with a doubled backslash
  inside it is JSON escaping, not a share.
- Twelve fixture cases from a real skill corpus, four must-fail and eight
  must-pass, so the shape that hid the paths stays covered.

## [0.6.0] - 2026-12-12

The portability gate now measures portability instead of remembering machines.

### Added

- `tests/paths.fixtures` and `tests/commands.fixtures`, with the runner inside
  `doctor.py`: every case states whether it must pass or fail, so a rule that
  stops matching the machine in front of it goes red here first. The failing
  cases come from a second host's skills, with agent ids and folder names
  replaced by placeholders.
- A command check: `TZ=`, `chmod`, `bash x.sh`, `export NAME=`, `setsid`,
  `nohup` and `/tmp` in skill text fail, unless the same line names the
  platform or says the step is optional. The OS assumption usually lives in the
  prose, where nothing used to look at it.
- `references/host-paths.md`: one `allow <prefix>  key <CONFIG_KEY>  why ...`
  line per host mount. The gate reads the key from `config.example.json` and
  fails the allowance when it is missing, so an exception cannot become a new
  blocklist.
- `config.py` in both skills resolves `%APPDATA%` on Windows, then
  `$XDG_CONFIG_HOME`, then `~/.config`. The gate requires that order.

### Changed

- The path check is an allowlist. A path passes when it is relative, starts with
  `~`, or arrives through an environment variable or a declared config key;
  everything else fails with the fix named in the message. Absolute paths that
  cover one operating system at a time (`/opt`, `/srv`, `/mnt`, `/Volumes`,
  `/private`, UNC shares) now fail, and a `/tmp` example fails too.
- `agent-chat-healthcheck`: routine setup is now deterministic. The skill calls
  `list_routines` first, updates the routine that already runs it whatever its
  name, and creates `transcript-healthcheck` only when none does. The instruction
  comes from `references/routine.md`, with no placeholder left in it, so a second
  host cannot end up with two routines reading the same chats.
- `.gitignore` now covers harness state that appears inside a checkout
  (`context-mode/`, `.codex/`, `.cursor/`, `.opencode/`), Python caches and
  virtualenvs, editor and OS clutter, and a scratch folder. No tracked file is
  matched by the new patterns.
- A skill that failed no longer prints `ok` after its failures.

### Fixed

- The Windows drive pattern needed two backslashes, so a path written the way a
  Windows host writes it passed the gate untouched.
- `portable-skill-repo-porting` cloned into `/tmp` in its own example, which the
  published gate approved and a Windows reader cannot follow.

## [0.5.0] - 2026-12-12

### Added

- `scripts/new_skill.py`: scaffolds `skills/<slug>/`, with or without a setup
  step, and inserts the catalog row in alphabetical order. Deterministic, never
  overwrites an existing folder.
- `.github/pull_request_template.md`: the review checklist, including a field
  for real run evidence.
- `CHANGELOG.md`, and this repository's first release tags.
- The gate now compiles every script, and fails on a syntax error.
- The gate checks the setup contract in code, not only in prose: an
  `OPENBOT_SKILLS_CONFIG` override, an `ASK:` line for a value that cannot be
  probed, and exit codes documented in the docstring.
- The gate runs `scripts/setup.py` with a temporary config and fails if the
  skill folder changed. This is what keeps an installed copy from being erased
  by the next update. `--fast` skips that run for a quick edit loop.

### Changed

- `agent-chat-healthcheck`: the setup docstring now states all three exit codes.

## [0.4.0] - 2026-12-11

### Added

- `portable-skill-repo-porting`: how this repository was built, with the trap
  that breaks each step.

## [0.3.0] - 2026-12-11

### Added

- `agent-designer`, with the rules block as schema in the repository and
  sentences on the host.

## [0.2.0] - 2026-12-11

### Added

- `local-skill-publishing`, `marketplace-skill-forking`.

## [0.1.0] - 2026-12-11

### Added

- Initial set: `agent-chat-healthcheck`, `publish-identity-gate`,
  `shared-branch-pr-flow`.
- `scripts/doctor.py` portability gate, run on every push and pull request.
- The setup contract: probe first, ask at most three questions, store the config
  outside the skill folder.
